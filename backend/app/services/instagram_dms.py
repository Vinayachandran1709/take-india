"""Answer a comment with one DM. The webhook and the backup check use the same two steps:
take_comment saves it once, and send_comment sends it once."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert

from app.core.clock import utc_now
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models import (
    InstagramAutoDm,
    InstagramComment,
    InstagramConnection,
    InstagramLogin,
    Merchant,
    Service,
)
from app.services import meta_api
from app.services.billing_service import billing_summary
from app.services.features import instagram_allowed
from app.services.instagram_account import keyed_hash, lose_connection
from app.services.instagram_words import matches
from app.services.payments.security import decrypt

LINK = "{link}"
MAX_DM_BYTES = 1000
# Meta sends a missed comment again for 36 hours, and the backup check reads as far back.
NEWEST = timedelta(days=2)
RECENT_POSTS = timedelta(days=30)
KEPT_FOR = timedelta(days=30)
SAME_PERSON = timedelta(hours=24)
# Meta allows 750 in one hour for one account.
HOURLY_LIMIT = 700
RETRY_MINUTES = (1, 5, 30, 120, 360)
CLAIM = timedelta(minutes=3)


def answers_allowed(merchant, now):
    return bool(merchant.is_active and instagram_allowed(merchant)
                and not billing_summary(merchant, now)["locked"])


def full_text(text, link):
    return text.replace(LINK, link) if LINK in text else f"{text} {link}"


def store_link(merchant, service_id=None):
    base = f"{get_settings().public_storefront_url.rstrip('/')}/{merchant.slug}"
    return f"{base}/services/{service_id}" if service_id else base


def choose(auto_dms, media_id, text, at):
    """One post wins over all posts, and a word wins over any comment."""
    fitting = [
        item for item in auto_dms
        if item.media_id in (None, media_id) and item.active_since <= at
        and (item.any_comment or matches(text, item.words))
    ]
    return min(fitting, key=lambda item: (
        item.media_id is None, item.any_comment, item.created_at, str(item.id),
    ), default=None)


async def active_auto_dms(db, merchant_id):
    return list(await db.scalars(select(InstagramAutoDm).where(
        InstagramAutoDm.merchant_id == merchant_id, InstagramAutoDm.is_active.is_(True),
    )))


async def take_comment(db, connection, comment, now):
    """Save a comment that gets a DM and return its id. The caller locked the connection."""
    person = comment.get("person")
    own = {connection.account_id, connection.app_user_id}
    if (
        not comment.get("id") or len(comment["id"]) > 80 or not person or person in own
        or (connection.username and comment.get("username") == connection.username)
        or comment.get("parent") or comment.get("live")
        or not now - NEWEST <= comment["at"]
    ):
        return None
    auto_dm = choose(
        await active_auto_dms(db, connection.merchant_id), comment.get("media"),
        comment.get("text") or "", comment["at"],
    )
    if auto_dm is None:
        return None
    person_hash = keyed_hash("instagram-person", connection.merchant_id, person)
    again = await db.scalar(select(InstagramComment.id).where(
        InstagramComment.merchant_id == connection.merchant_id,
        InstagramComment.auto_dm_id == auto_dm.id, InstagramComment.person_hash == person_hash,
        InstagramComment.comment_id != comment["id"],
        InstagramComment.status.in_(("QUEUED", "SENDING", "SENT", "UNKNOWN")),
        InstagramComment.created_at > now - SAME_PERSON,
    ).limit(1))
    saved = await db.scalar(insert(InstagramComment).values(
        id=uuid.uuid4(), merchant_id=connection.merchant_id, comment_id=comment["id"],
        auto_dm_id=auto_dm.id, person_hash=person_hash,
        status="SKIPPED" if again else "QUEUED", error_code="same_person" if again else None,
        next_attempt_at=None if again else now, commented_at=comment["at"], created_at=now,
    ).on_conflict_do_nothing(index_elements=["comment_id"]).returning(InstagramComment.id))
    return None if again else saved


async def lock_connection(db, *conditions):
    return await db.scalar(select(InstagramConnection).where(
        InstagramConnection.status == "CONNECTED", *conditions,
    ).with_for_update())


def later(row, now):
    """The next try, or None when it was tried often enough."""
    if row.attempts > len(RETRY_MINUTES):
        return None
    return now + timedelta(minutes=RETRY_MINUTES[row.attempts - 1])


def close(row, status, error=None):
    row.status, row.error_code = status, error
    row.next_attempt_at = row.locked_until = None


async def _claim(db, identifier, now):
    """Mark the DM or the public reply as being sent, and return what is needed to send it."""
    row = await db.scalar(select(InstagramComment).where(
        InstagramComment.id == identifier, InstagramComment.next_attempt_at <= now,
    ).with_for_update(skip_locked=True))
    if row is None:
        return None
    replying = row.status == "SENT"
    connection = await db.scalar(select(InstagramConnection).where(
        InstagramConnection.merchant_id == row.merchant_id,
        InstagramConnection.status == "CONNECTED",
    ))
    merchant = await db.get(Merchant, row.merchant_id)
    auto_dm = await db.get(InstagramAutoDm, row.auto_dm_id) if row.auto_dm_id else None
    if (
        connection is None or auto_dm is None or not auto_dm.is_active
        or not answers_allowed(merchant, now) or (replying and not auto_dm.reply_text)
        or now - row.commented_at > timedelta(days=6)
    ):
        if replying:
            row.reply_status, row.next_attempt_at = "FAILED", None
        else:
            close(row, "SKIPPED", "not_allowed")
        return None
    if replying:
        text = auto_dm.reply_text
        row.reply_status = "SENDING"
    else:
        sent = await db.scalar(select(func.count(InstagramComment.id)).where(
            InstagramComment.merchant_id == row.merchant_id,
            or_(InstagramComment.sent_at > now - timedelta(hours=1),
                InstagramComment.status == "SENDING"),
        ))
        if sent >= HOURLY_LIMIT:
            row.next_attempt_at = now + timedelta(minutes=10)
            return None
        service = await db.scalar(select(Service.id).where(
            Service.id == auto_dm.service_id, Service.merchant_id == row.merchant_id,
            Service.is_active.is_(True),
        )) if auto_dm.service_id else None
        text = full_text(auto_dm.dm_text, store_link(merchant, service))
        row.status = "SENDING"
    row.attempts += 1
    row.next_attempt_at, row.locked_until = None, now + CLAIM
    token = decrypt(connection.token_encrypted)
    return replying, row.comment_id, connection.account_id, token, text


async def _send(replying, comment_id, account_id, token, text):
    if replying:
        return await meta_api.call(
            "POST", f"{meta_api.INSTAGRAM}/{comment_id}/replies", token=token,
            json={"message": text},
        )
    return await meta_api.call(
        "POST", f"{meta_api.INSTAGRAM}/{account_id}/messages", token=token,
        json={"recipient": {"comment_id": comment_id}, "message": {"text": text}},
    )


async def _record(db, identifier, replying, token, answer, now):
    """Save what Meta answered. True means that the public reply comes next."""
    connection = None
    if answer.token_ended:
        merchant_id = await db.scalar(select(InstagramComment.merchant_id).where(
            InstagramComment.id == identifier))
        connection = await lock_connection(db, InstagramConnection.merchant_id == merchant_id)
    # Deleting an auto DM locks it before its comments, so lock in the same order here.
    auto_dm = await db.scalar(select(InstagramAutoDm).where(InstagramAutoDm.id.in_(
        select(InstagramComment.auto_dm_id).where(InstagramComment.id == identifier),
    )).with_for_update())
    row = await db.scalar(select(InstagramComment).where(
        InstagramComment.id == identifier,
    ).with_for_update())
    if row is None:
        return False
    row.locked_until = None
    status = {"ok": "SENT", "unknown": "UNKNOWN"}.get(answer.outcome, "FAILED")
    if answer.outcome == "retry" and (again := later(row, now)):
        status, row.next_attempt_at = "QUEUED", again
    row.error_code = None if answer.ok else answer.error
    if replying:
        row.reply_status = status
    else:
        row.status = status
    # A new login may have replaced the token while this call was running.
    if connection is not None and decrypt(connection.token_encrypted) == token:
        await lose_connection(db, connection, now)
    if replying or not answer.ok:
        return False
    row.sent_at = now
    if auto_dm is None:
        return False
    auto_dm.sent_count += 1
    if not auto_dm.reply_text:
        return False
    row.reply_status, row.attempts, row.next_attempt_at = "QUEUED", 0, now
    return True


async def send_comment(identifier):
    """The DM first, and the public reply only after Meta accepted the DM."""
    more = True
    while more:
        async with SessionLocal() as db, db.begin():
            claimed = await _claim(db, identifier, utc_now())
        if claimed is None:
            return
        replying, _, _, token, _ = claimed
        answer = await _send(*claimed)
        async with SessionLocal() as db, db.begin():
            more = await _record(db, identifier, replying, token, answer, utc_now())


def meta_time(value, fallback=None):
    """Seconds, milliseconds, or the text form of the comments list."""
    if isinstance(value, str) and not value.isdecimal():
        try:
            return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S%z").astimezone(UTC)
        except ValueError:
            return fallback
    seconds = meta_api.number(value)
    if not seconds:
        return fallback
    try:
        return datetime.fromtimestamp(seconds / 1000 if seconds > 10**11 else seconds, UTC)
    except (OverflowError, OSError, ValueError):
        return fallback


def listed_comment(item, media_id):
    """A row of Meta's comments list in the form that take_comment expects."""
    writer = item.get("from") if isinstance(item.get("from"), dict) else {}
    username = item.get("username") or writer.get("username")
    at = meta_time(item.get("timestamp"))
    return at and {
        "id": str(item.get("id") or ""), "media": media_id, "text": str(item.get("text") or ""),
        "person": str(writer.get("id") or username or ""), "username": username,
        "parent": item.get("parent_id"), "at": at,
    }


def webhook_comment(entry, value, now):
    """The same for one webhook event. Meta documents two shapes of it."""
    writer = value.get("from") if isinstance(value.get("from"), dict) else {}
    media = value.get("media") if isinstance(value.get("media"), dict) else {}
    media_id, parent = str(media.get("id") or ""), value.get("parent_id")
    return {
        "id": str(value.get("comment_id") or value.get("id") or ""), "media": media_id,
        "text": str(value.get("text") or ""),
        "person": str(writer.get("id") or writer.get("username") or ""),
        "username": writer.get("username"),
        "parent": parent if parent and str(parent) != media_id else None,
        "live": str(media.get("media_product_type") or "").upper() == "LIVE",
        "at": min(meta_time(entry.get("time"), now), now),
    }


async def _post_ids(connection, token, auto_dms, now):
    """Posts with their own auto DM, and recent posts when one is for all posts."""
    found = {item.media_id for item in auto_dms if item.media_id}
    if all(item.media_id for item in auto_dms):
        return found, None
    answer = await meta_api.call(
        "GET", f"{meta_api.INSTAGRAM}/{connection.account_id}/media", token=token,
        params={"fields": "id,timestamp,comments_count", "limit": 24},
    )
    for item in answer.data.get("data") or []:
        at = meta_time(item.get("timestamp"))
        if at and at > now - RECENT_POSTS and item.get("comments_count") != 0:
            found.add(str(item["id"]))
    return found, answer


async def _new_comments(token, media_id, since):
    found, params = [], {
        "fields": "id,text,timestamp,username,from,parent_id", "limit": 50,
    }
    for _ in range(6):
        answer = await meta_api.call(
            "GET", f"{meta_api.INSTAGRAM}/{media_id}/comments", token=token, params=params,
        )
        if not answer.ok:
            return found, answer
        rows = [item for item in answer.data.get("data") or [] if isinstance(item, dict)]
        comments = [item for item in (listed_comment(row, media_id) for row in rows) if item]
        found += [item for item in comments if item["at"] >= since]
        after = ((answer.data.get("paging") or {}).get("cursors") or {}).get("after")
        # Newest first, so an old comment means that the rest is older.
        if not after or not comments or comments[-1]["at"] < since:
            break
        params = {**params, "after": after}
    return found, answer


async def check_account(make_session, identifier, now):
    """Read new comments of one account and save the ones that get a DM."""
    async with make_session() as db, db.begin():
        connection = await lock_connection(db, InstagramConnection.id == identifier)
        if connection is None:
            return []
        connection.checked_at = now
        merchant = await db.get(Merchant, connection.merchant_id)
        auto_dms = await active_auto_dms(db, connection.merchant_id)
        if not auto_dms or not answers_allowed(merchant, now):
            return []
        saved = connection.token_encrypted
        db.expunge_all()
    token, comments = decrypt(saved), []
    posts, answer = await _post_ids(connection, token, auto_dms, now)
    since = max(now - NEWEST, min(item.active_since for item in auto_dms))
    ended = bool(answer and answer.token_ended)
    for media_id in sorted(posts):
        if ended:
            break
        found, answer = await _new_comments(token, media_id, since)
        comments += found
        ended = answer.token_ended
    async with make_session() as db, db.begin():
        connection = await lock_connection(
            db, InstagramConnection.id == identifier, InstagramConnection.token_encrypted == saved,
        )
        if connection is None:
            return []
        if ended:
            await lose_connection(db, connection, now)
            return []
        # The first comment of a person gets the answer.
        rows = [await take_comment(db, connection, item, now)
                for item in sorted(comments, key=lambda item: (item["at"], item["id"]))]
    return [row for row in rows if row]


async def clean_up(make_session, now):
    async with make_session() as db, db.begin():
        await db.execute(delete(InstagramComment).where(
            InstagramComment.created_at <= now - KEPT_FOR))
        await db.execute(delete(InstagramLogin).where(InstagramLogin.expires_at <= now))
        # The process stopped during a call, so Meta may have done it. Never send it again.
        stopped = InstagramComment.locked_until < now
        await db.execute(update(InstagramComment).where(
            stopped, InstagramComment.reply_status == "SENDING",
        ).values(reply_status="UNKNOWN", locked_until=None))
        await db.execute(update(InstagramComment).where(
            stopped, InstagramComment.status == "SENDING",
        ).values(status="UNKNOWN", locked_until=None))


async def due(make_session, now):
    async with make_session() as db:
        return list(await db.scalars(select(InstagramComment.id).where(
            InstagramComment.next_attempt_at <= now,
        ).order_by(InstagramComment.next_attempt_at, InstagramComment.id).limit(200)))


async def accounts(make_session):
    async with make_session() as db:
        return list(await db.scalars(select(InstagramConnection.id).where(
            InstagramConnection.status == "CONNECTED",
        ).order_by(InstagramConnection.checked_at.asc().nulls_first()).limit(200)))
