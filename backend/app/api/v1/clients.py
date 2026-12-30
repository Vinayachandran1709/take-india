import csv
import io
import json
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import String, cast, func, literal, or_, select

from app.api.dependencies import CurrentClock, CurrentMerchant, DatabaseSession
from app.api.v1.follow_up import distinct_items, recently_held_session_services
from app.api.v1.operations import csv_cell
from app.core.exceptions import AppError
from app.core.phone import normalize_phone_number
from app.core.verticals import is_clinic
from app.jobs.data_deletion import erase_customer
from app.models import (
    Booking,
    ClientPlan,
    Customer,
    ImportRun,
    Merchant,
    MoneyEntry,
    NextVisit,
    Person,
    PlanUse,
)
from app.services.client_import import COLUMNS, FILE_MAX, build_preview, read_upload, write_import
from app.services.consents import message_consent, offers_consent, stop_client_messages
from app.services.people import require_household_room
from app.services.plans import class_attendance_history
from app.services.quick_add import business_date

router = APIRouter(prefix="/merchants/me/clients", tags=["owner clients"])
consent_router = APIRouter(prefix="/merchants/me/clients", tags=["owner clients"])
PageOffset = Annotated[int, Query(ge=0, le=100000)]
ClientFilter = Literal["all", "with-plan", "fees", "not-seen"]


class ClientEdit(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    phone: str = Field(min_length=1, max_length=40)


class NewClient(ClientEdit):
    """The browser chooses the id, so a repeated save finds the same client."""

    id: UUID
    people: list[Annotated[str, Field(min_length=1, max_length=160)]] = Field(
        default_factory=list, max_length=10,
    )
    permission: bool = False


class PersonEdit(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    note: str | None = Field(default=None, max_length=500)
    active: bool = True


def clean_name(name):
    if not (value := " ".join(name.split())):
        raise AppError("INVALID_NAME", "Enter a name.", 400)
    return value


def client_phone(value):
    try:
        return normalize_phone_number(value)
    except ValueError as exc:
        raise AppError("INVALID_PHONE", "Enter a valid mobile number.", 400) from exc


async def refuse_saved_phone(db, merchant, phone, *, except_for=None):
    query = select(Customer).where(
        Customer.merchant_id == merchant.id, Customer.phone_number == phone,
    )
    if except_for is not None:
        query = query.where(Customer.id != except_for)
    duplicate = await db.scalar(query)
    if duplicate:
        raise AppError(
            "PHONE_EXISTS",
            f"This number is already saved for {duplicate.full_name}.",
            409,
            {"id": duplicate.id, "name": duplicate.full_name},
        )


def private(response):
    response.headers["Cache-Control"] = "no-store"


async def find_client(db, merchant, identifier):
    client = await db.scalar(
        select(Customer).where(
            Customer.merchant_id == merchant.id,
            Customer.id == identifier,
            ~Customer.phone_number.startswith("deleted-"),
        )
    )
    if client is None:
        raise AppError("NOT_FOUND", "Client not found", 404)
    return client


async def lock_client_tables(db, merchant):
    await db.execute(select(Merchant.id).where(Merchant.id == merchant.id).with_for_update())


def clients_query(merchant, search, view, now, *, held_services=()):
    result = select(Customer).where(Customer.merchant_id == merchant.id)
    if search:
        names = select(Person.customer_id).where(
            Person.merchant_id == merchant.id,
            Person.name.icontains(search, autoescape=True),
            Person.is_active.is_(True),
        )
        result = result.where(
            or_(
                Customer.full_name.icontains(search, autoescape=True),
                Customer.phone_number.contains(search, autoescape=True),
                Customer.id.in_(names),
            )
        )
    if view == "with-plan":
        covered = select(ClientPlan.customer_id).where(
            ClientPlan.merchant_id == merchant.id,
            ClientPlan.status == "ACTIVE",
        )
        result = result.where(Customer.id.in_(covered))
    elif view in {"fees", "not-seen"}:
        follow = distinct_items(merchant, view, now, held_services=held_services)
        result = result.where(Customer.id.in_(select(follow.c.client_id)))
    return result.where(~Customer.phone_number.startswith("deleted-"))


def plan_summary(plan, used):
    return {
        "id": plan.id,
        "person_id": plan.person_id,
        "name": plan.name,
        "kind": plan.kind,
        "status": plan.status,
        "paid_till": plan.paid_till,
        "sessions_left": max(0, plan.sessions_total - used) if plan.kind == "SESSIONS" else None,
    }


async def plan_rows(db, merchant, ids, *, active=False, limit=None):
    if not ids:
        return []
    used = (
        select(func.coalesce(func.sum(PlanUse.sessions), 0))
        .where(PlanUse.client_plan_id == ClientPlan.id, PlanUse.merchant_id == merchant.id)
        .correlate(ClientPlan)
        .scalar_subquery()
    )
    query = select(ClientPlan, used).where(
        ClientPlan.merchant_id == merchant.id,
        ClientPlan.customer_id.in_(ids),
    )
    if active:
        query = query.where(ClientPlan.status == "ACTIVE")
    return (
        await db.execute(
            query.order_by(
                ClientPlan.customer_id,
                ClientPlan.created_at.desc(),
                ClientPlan.id,
            ).limit(limit)
        )
    ).all()


@router.get("")
async def list_clients(
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
    search: Annotated[str, Query(max_length=160)] = "",
    view: ClientFilter = "all",
    offset: PageOffset = 0,
):
    private(response)
    now = clock()
    held_services = (
        await recently_held_session_services(db, merchant, now) if view == "not-seen" else ()
    )
    query = clients_query(merchant, search.strip(), view, now, held_services=held_services)
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    clients = list(
        await db.scalars(query.order_by(Customer.full_name, Customer.id).offset(offset).limit(25))
    )
    ids = [row.id for row in clients]
    if not ids:
        return {"items": [], "total": total}
    people = {}
    for person in await db.scalars(
        select(Person)
        .where(
            Person.merchant_id == merchant.id,
            Person.customer_id.in_(ids),
            Person.is_active.is_(True),
        )
        .order_by(Person.name)
    ):
        people.setdefault(person.customer_id, []).append(person.name)
    plans = {}
    for plan, used in await plan_rows(db, merchant, ids, active=True):
        plans.setdefault(plan.customer_id, plan_summary(plan, used))
    next_days = dict(
        (
            await db.execute(
                select(
                    Booking.customer_id,
                    func.min(Booking.booking_date),
                )
                .where(
                    Booking.merchant_id == merchant.id,
                    Booking.customer_id.in_(ids),
                    Booking.booking_date >= business_date(merchant, now),
                    Booking.booking_status.in_(("CONFIRMED", "PAYMENT_UNDER_REVIEW")),
                )
                .group_by(Booking.customer_id)
            )
        ).all()
    )
    return {
        "total": total,
        "items": [
            {
                "id": row.id,
                "full_name": row.full_name,
                "phone_number": row.phone_number,
                "people": people.get(row.id, []),
                "last_visit_date": row.last_visit_date,
                "next_date": next_days.get(row.id),
                "plan": plans.get(row.id),
            }
            for row in clients
        ],
    }


def people_names(payload):
    names = {person.casefold(): person for person in map(clean_name, payload.people)}
    return list(names.values()) or [clean_name(payload.name)]


async def same_client(db, saved, payload):
    people = await db.scalars(select(Person.name).where(
        Person.merchant_id == saved.merchant_id, Person.customer_id == saved.id,
    ))
    return (saved.full_name == clean_name(payload.name)
            and bool(saved.messages_ok_at) == payload.permission
            and sorted(people) == sorted(people_names(payload)))


@router.post("", status_code=201)
async def add_client(
    payload: NewClient,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
):
    private(response)
    await lock_client_tables(db, merchant)
    phone = client_phone(payload.phone)
    saved = await db.get(Customer, payload.id)
    if saved is not None:
        if saved.merchant_id == merchant.id and saved.phone_number == phone:
            if not await same_client(db, saved, payload):
                # The first save worked. Do not say that a later correction was saved too.
                await refuse_saved_phone(db, merchant, phone)
            return {"id": saved.id}
        raise AppError("REQUEST_USED", "Open Add client again and save once more.", 409)
    await refuse_saved_phone(db, merchant, phone)
    name = clean_name(payload.name)
    client = Customer(id=payload.id, merchant_id=merchant.id, phone_number=phone, full_name=name)
    if payload.permission:
        client.messages_ok_at, client.messages_ok_version = clock(), "owner-1"
    db.add(client)
    await db.flush()
    db.add_all(
        Person(merchant_id=merchant.id, customer_id=client.id, name=person)
        for person in people_names(payload)
    )
    await db.commit()
    return {"id": client.id}


@router.get("/example.csv")
async def example(response: Response, merchant: CurrentMerchant):
    private(response)
    return Response(
        "Name,Phone,Person,Plan,Batch,Fee,Paid till,Sessions left,Last visit,Note\r\n"
        "Sample Parent,9000000001,Sample Student,,,,,,,\r\n"
        "Sample Client,9000000002,Sample Client,,,,,,,\r\n",
        media_type="text/csv",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": 'attachment; filename="clients-example.csv"',
        },
    )


async def file_preview(db, merchant, request, format, mapping, now):
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > FILE_MAX:
            raise AppError("IMPORT_FILE_INVALID", "Choose a file no bigger than 2 MB.", 400)
        data.extend(chunk)
    headers, rows = read_upload("clients." + format, bytes(data))
    try:
        selected = json.loads(mapping) if mapping else None
    except (ValueError, RecursionError) as exc:
        raise AppError("IMPORT_FILE_INVALID", "Choose columns from this file.", 400) from exc
    if selected is not None and not isinstance(selected, dict):
        raise AppError("IMPORT_FILE_INVALID", "Choose columns from this file.", 400)
    used, ready, rejected = await build_preview(db, merchant, headers, rows, selected, now)
    return headers, used, ready, rejected


@router.post("/import/preview")
async def preview_upload(
    merchant: CurrentMerchant,
    db: DatabaseSession,
    response: Response,
    request: Request,
    clock: CurrentClock,
    format: Literal["csv", "xlsx"],
    mapping: Annotated[str, Query(max_length=2000)] = "",
):
    private(response)
    headers, used, ready, errors = await file_preview(
        db, merchant, request, format, mapping, clock(),
    )
    return {
        "headers": headers,
        "mapping": used,
        "columns": list(COLUMNS),
        "note_ignored": is_clinic(merchant),
        "ready_count": len(ready),
        "errors": errors,
        "ready": [
            {k: row[k] for k in ("row", "name", "person", "plan_name", "paid_till", "last_visit")}
            for row in ready
        ],
    }


@router.post("/import")
async def import_upload(
    merchant: CurrentMerchant,
    db: DatabaseSession,
    response: Response,
    clock: CurrentClock,
    request: Request,
    format: Literal["csv", "xlsx"],
    request_id: UUID,
    mapping: Annotated[str, Query(max_length=2000)] = "",
    permission: bool = False,
):
    private(response)
    await lock_client_tables(db, merchant)
    record = await db.scalar(
        select(ImportRun).where(
            ImportRun.merchant_id == merchant.id,
            ImportRun.request_id == request_id,
        )
    )
    if record is None:
        _, _, ready, _ = await file_preview(db, merchant, request, format, mapping, clock())
        if not ready:
            raise AppError("IMPORT_EMPTY", "There are no ready rows to import.", 400)
        record = await write_import(db, merchant, request_id, clock(), ready, permission)
        await db.commit()
    return {"created": record.rows_created, "updated": record.rows_updated}


@router.get("/export.csv")
async def export_rows(
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    search: Annotated[str, Query(max_length=160)] = "",
    view: ClientFilter = "all",
):
    now = clock()
    held_services = (
        await recently_held_session_services(db, merchant, now) if view == "not-seen" else ()
    )
    ids = clients_query(merchant, search.strip(), view, now,
                        held_services=held_services).with_only_columns(Customer.id)
    balance = (
        select(func.coalesce(func.sum(PlanUse.sessions), 0))
        .where(
            PlanUse.merchant_id == merchant.id,
            PlanUse.client_plan_id == ClientPlan.id,
        )
        .correlate(ClientPlan)
        .scalar_subquery()
    )
    query = (
        select(
            Customer.full_name,
            Customer.phone_number,
            Person.name,
            ClientPlan.name,
            ClientPlan.paid_till,
            ClientPlan.sessions_total,
            ClientPlan.kind,
            balance,
        )
        .outerjoin(
            Person,
            (Person.customer_id == Customer.id)
            & (Person.merchant_id == merchant.id)
            & Person.is_active.is_(True),
        )
        .outerjoin(
            ClientPlan,
            (ClientPlan.person_id == Person.id)
            & (ClientPlan.merchant_id == merchant.id)
            & (ClientPlan.status == "ACTIVE"),
        )
        .where(Customer.merchant_id == merchant.id, Customer.id.in_(ids))
        .order_by(
            Customer.full_name,
            Customer.id,
            Person.name,
            ClientPlan.id,
        )
        .execution_options(yield_per=500)
    )

    async def stream():
        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer, quoting=csv.QUOTE_ALL)
        writer.writerow(["Name", "Phone", "Person", "Plan", "Paid till", "Sessions left"])
        yield buffer.getvalue()
        result = await db.stream(query)
        try:
            async for name, phone, person, plan, paid_till, sessions, kind, used in result:
                buffer.seek(0)
                buffer.truncate(0)
                writer.writerow(
                    [
                        csv_cell(value)
                        for value in (
                            name,
                            phone,
                            person,
                            plan,
                            paid_till,
                            max(0, sessions - used) if kind == "SESSIONS" else None,
                        )
                    ]
                )
                yield buffer.getvalue()
        finally:
            await result.close()

    return StreamingResponse(
        stream(),
        media_type="text/csv",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": 'attachment; filename="clients.csv"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/{client_id}")
async def client_profile(
    client_id: UUID,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
    offset: PageOffset = 0,
):
    private(response)
    client = await find_client(db, merchant, client_id)
    today = business_date(merchant, clock())
    people = list(
        await db.scalars(
            select(Person)
            .where(
                Person.merchant_id == merchant.id,
                Person.customer_id == client_id,
            )
            .order_by(Person.is_active.desc(), Person.name, Person.id)
            .limit(50)
        )
    )
    bookings = select(Booking).where(
        Booking.merchant_id == merchant.id, Booking.customer_id == client_id
    )
    up = bookings.where(
        Booking.booking_date >= today,
        Booking.booking_status.in_(("CONFIRMED", "PAYMENT_UNDER_REVIEW")),
    )
    past = bookings.where(
        or_(
            Booking.booking_date < today,
            Booking.booking_status.in_(("COMPLETED", "NO_SHOW", "CANCELLED")),
        )
    )
    future_rows = await db.scalars(up.order_by(Booking.booking_date, Booking.start_time).limit(20))
    past_visits = past.with_only_columns(
        Booking.id, Booking.booking_date.label("date"), Booking.start_time.label("time"),
        Booking.service_title.label("title"), cast(Booking.booking_status, String).label("status"),
        literal(True).label("booking"),
    )
    class_visits = class_attendance_history(merchant.id).where(
        ClientPlan.customer_id == client_id,
    ).add_columns(literal(False).label("booking"))
    history = past_visits.union_all(class_visits).subquery()
    past_rows = (await db.execute(
        select(history).order_by(history.c.date.desc(), history.c.time.desc(), history.c.id)
        .offset(offset).limit(20)
    )).mappings()
    past_count = await db.scalar(select(func.count()).select_from(history))
    active_visit = (
        await db.execute(
            select(NextVisit.id, NextVisit.due_on)
            .where(
                NextVisit.merchant_id == merchant.id,
                NextVisit.customer_id == client_id,
                NextVisit.status == "WAITING",
            )
            .order_by(NextVisit.due_on)
            .limit(1)
        )
    ).one_or_none()
    plans = [
        plan_summary(plan, used)
        for plan, used in await plan_rows(db, merchant, [client_id], limit=50)
    ]
    money = (
        await db.execute(
            select(MoneyEntry.received_on, MoneyEntry.amount, MoneyEntry.kind)
            .where(
                MoneyEntry.merchant_id == merchant.id,
                MoneyEntry.voided_at.is_(None),
                or_(
                    MoneyEntry.booking_id.in_(bookings.with_only_columns(Booking.id)),
                    MoneyEntry.client_plan_id.in_(
                        select(ClientPlan.id).where(
                            ClientPlan.customer_id == client_id,
                            ClientPlan.merchant_id == merchant.id,
                        )
                    ),
                ),
            )
            .order_by(MoneyEntry.received_on.desc(), MoneyEntry.id)
            .limit(20)
        )
    ).all()

    def viewing(row):
        return {
            "id": row.id,
            "title": row.service_title,
            "date": row.booking_date,
            "time": row.start_time,
            "status": row.booking_status,
        }

    return {
        "id": client.id,
        "name": client.full_name,
        "phone": client.phone_number,
        "message_allowed": message_consent(client),
        "offers_allowed": offers_consent(client),
        "permission_since": client.messages_ok_at,
        "offers_since": client.offers_opt_in_at,
        "stopped_at": client.messages_stopped_at,
        "people": [
            {
                "id": row.id,
                "name": row.name,
                "active": row.is_active,
                **({} if is_clinic(merchant) else {"note": row.notes}),
            }
            for row in people
        ],
        "notes_allowed": not is_clinic(merchant),
        "plans": plans,
        "past_count": past_count,
        "upcoming": [viewing(row) for row in future_rows],
        "past": [dict(row) for row in past_rows],
        "next_visit": {"id": active_visit.id, "date": active_visit.due_on}
        if active_visit
        else None,
        "money": [
            {"date": day, "amount": str(amount), "kind": kind} for day, amount, kind in money
        ],
    }


@router.patch("/{client_id}")
async def update_client(
    client_id: UUID,
    payload: ClientEdit,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    response: Response,
):
    private(response)
    await lock_client_tables(db, merchant)
    client = await find_client(db, merchant, client_id)
    phone = client_phone(payload.phone)
    await refuse_saved_phone(db, merchant, phone, except_for=client_id)
    if phone != client.phone_number:
        client.messages_ok_at = client.messages_ok_version = None
        client.offers_opt_in_at = client.offers_opt_in_version = None
    client.full_name, client.phone_number = clean_name(payload.name), phone
    await db.commit()
    return {"saved": True}


async def save_person(db, merchant, client, payload, person_id):
    if is_clinic(merchant) and "note" in payload.model_fields_set:
        raise AppError("INVALID_NOTE", "Notes are unavailable for clinics.", 400)
    name = clean_name(payload.name)
    existing = await db.scalar(
        select(Person).where(
            Person.merchant_id == merchant.id,
            Person.customer_id == client.id,
            Person.is_active.is_(True),
            func.lower(Person.name) == name.lower(),
        )
    )
    person = await db.scalar(
        select(Person).where(
            Person.id == person_id,
            Person.merchant_id == merchant.id,
            Person.customer_id == client.id,
        )
    )
    if existing and existing.id != person_id:
        raise AppError("PERSON_EXISTS", "That name is already saved.", 409)
    if payload.active and (person is None or not person.is_active):
        current = await db.scalar(select(func.count(Person.id)).where(
            Person.merchant_id == merchant.id, Person.customer_id == client.id,
            Person.is_active.is_(True),
        ))
        require_household_room(current)
    if person is None:
        person = Person(id=person_id, merchant_id=merchant.id, customer_id=client.id, name=name)
        db.add(person)
    person.name, person.is_active = name, payload.active
    person.notes = (payload.note or "").strip() or None
    await db.commit()
    return {"id": person.id}


@router.put("/{client_id}/people/{person_id}")
async def edit_person(
    client_id: UUID,
    person_id: UUID,
    payload: PersonEdit,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    response: Response,
):
    private(response)
    await lock_client_tables(db, merchant)
    client = await find_client(db, merchant, client_id)
    allocated = await db.scalar(select(Person.id).where(Person.id == person_id))
    in_client = await db.scalar(
        select(Person.id).where(
            Person.id == person_id,
            Person.merchant_id == merchant.id,
            Person.customer_id == client_id,
        )
    )
    if allocated and not in_client:
        raise AppError("NOT_FOUND", "Person not found", 404)
    return await save_person(db, merchant, client, payload, person_id)


@consent_router.post("/{client_id}/stop")
async def stop_messages(
    client_id: UUID,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
):
    private(response)
    await lock_client_tables(db, merchant)
    client = await find_client(db, merchant, client_id)
    from types import SimpleNamespace

    await stop_client_messages(
        db, SimpleNamespace(merchant_id=merchant.id, customer_id=client.id), clock()
    )
    await db.commit()
    return {"stopped": True}


@router.delete("/{client_id}", status_code=204)
async def delete_client(
    client_id: UUID,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    response: Response,
):
    private(response)
    await lock_client_tables(db, merchant)
    client = await find_client(db, merchant, client_id)
    await erase_customer(db, merchant, client.phone_number, apply=True)
    await db.commit()
