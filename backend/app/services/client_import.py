import csv
import io
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import PurePosixPath
from zipfile import BadZipFile, ZipFile

from defusedxml.common import DefusedXmlException
from sqlalchemy import func, select

from app.core.exceptions import AppError
from app.core.phone import normalize_phone_number
from app.core.verticals import is_clinic
from app.models import (
    BatchSchedule,
    ClientPlan,
    Customer,
    ImportRun,
    Person,
    PlanBatch,
    PlanOffer,
    PlanOfferService,
    PlanUse,
    ScheduleException,
    Service,
)
from app.services.availability_service import class_capacity_calendar
from app.services.booking_rules import booking_window_end
from app.services.people import MAX_ACTIVE_PEOPLE, household_has_room, require_household_room
from app.services.plans import activate_without_payment, add_batches, snapshot_plan
from app.services.quick_add import business_date
from app.services.schedule_exceptions import resolve_session

FILE_MAX = 2 * 1024 * 1024
UNPACKED_MAX = 20 * 1024 * 1024
ROW_MAX = 2000
COLUMNS = {
    "name": ("name", "client", "customer", "student"),
    "phone": ("phone", "mobile", "contact", "phone number"),
    "person": ("person", "student name", "child"),
    "plan": ("plan", "membership", "package"),
    "batch": ("batch", "class"),
    "fee": ("fee", "amount"),
    "paid_till": ("paid till", "paid upto", "paid up to", "due date"),
    "sessions_left": ("sessions left", "remaining sessions"),
    "last_visit": ("last visit", "last attended"),
    "note": ("note", "notes"),
}


def invalid(message):
    return AppError("IMPORT_FILE_INVALID", message, 400)


def validated_xlsx(data):
    try:
        with ZipFile(io.BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) > 1000 or sum(item.file_size for item in members) > UNPACKED_MAX:
                raise invalid("The workbook is too large when opened.")
            names = [item.filename.casefold() for item in members]
            if len(set(names)) != len(names):
                raise invalid("The workbook has repeated parts.")
            if any("vbaproject" in name or name.startswith("xl/externallinks/") for name in names):
                raise invalid(
                    "Save the first sheet as a plain .xlsx file without macros or external links."
                )
            if any(
                item.flag_bits & 1
                or PurePosixPath(item.filename).is_absolute()
                or ".." in PurePosixPath(item.filename).parts
                for item in members
            ):
                raise invalid("This workbook has an unsupported file structure.")
    except BadZipFile as exc:
        raise invalid("This file is not a readable Excel workbook.") from exc


def xlsx_rows(data):
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException

    validated_xlsx(data)
    try:
        workbook = load_workbook(
            io.BytesIO(data), read_only=True, data_only=False, keep_links=False
        )
        cached = load_workbook(io.BytesIO(data), read_only=True, data_only=True, keep_links=False)
        try:
            sheet, values = workbook.worksheets[0], cached.worksheets[0]
            sheet.reset_dimensions()
            values.reset_dimensions()
            for cells, calculated in zip(
                sheet.iter_rows(max_col=51),
                values.iter_rows(max_col=51, values_only=True),
                strict=True,
            ):
                yield [
                    (calculated[index] if calculated[index] is not None else UncachedFormula)
                    if cell.data_type == "f"
                    else cell.value
                    for index, cell in enumerate(cells)
                ]
        finally:
            workbook.close()
            cached.close()
    except (
        BadZipFile,
        DefusedXmlException,
        InvalidFileException,
        IndexError,
        KeyError,
        ValueError,
    ) as exc:
        raise invalid("This file is not a readable Excel workbook.") from exc


UncachedFormula = object()


def read_upload(filename, data):
    if not data or len(data) > FILE_MAX:
        raise invalid("Choose a file no bigger than 2 MB.")
    suffix = PurePosixPath(filename or "").suffix.lower()
    if suffix == ".xlsx":
        source = xlsx_rows(data)
    elif suffix == ".csv":
        try:
            source = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
        except UnicodeDecodeError as exc:
            raise invalid("Save the CSV with UTF-8 encoding.") from exc
    else:
        raise invalid("Choose a .csv or .xlsx file.")
    rows = []
    try:
        for index, cells in enumerate(source):
            if index > ROW_MAX:
                raise invalid("Use at most 2,000 rows.")
            if len(cells) > 50 and any(value not in ("", None) for value in cells[50:]):
                raise invalid("Use at most 50 columns for the first sheet.")
            if any(isinstance(value, str) and len(value) > 2000 for value in cells):
                raise invalid("One of the cells contains too much text.")
            rows.append(cells[:50])
    except csv.Error as exc:
        raise invalid("One of the CSV lines could not be read.") from exc
    if not rows:
        raise invalid("Add the column titles and at least one client.")
    headers = [
        str(value or "").strip()[:120] if value is not UncachedFormula else "" for value in rows[0]
    ]
    return headers, rows[1:]


def parse_date(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        text = str(value).strip()
        if "/" in text:
            day, month, year = map(int, text.split("/"))
            return date(year, month, day)
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError("use a date in day/month/year format") from exc


def clean_mapping(headers, override):
    if override is None:
        titles = [" ".join(header.casefold().replace("_", " ").split()) for header in headers]
        return {
            field: next((index for index, title in enumerate(titles) if title in aliases), None)
            for field, aliases in COLUMNS.items()
        }
    if set(override) - COLUMNS.keys() or any(
        value is not None and (type(value) is not int or not 0 <= value < len(headers))
        for value in override.values()
    ):
        raise invalid("Choose columns from this file.")
    return {field: override.get(field) for field in COLUMNS}


WEEKDAYS = ("Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat")


def batch_aliases(batch_rows):
    groups = defaultdict(list)
    for batch, title in batch_rows:
        key = title, batch.service_id, batch.start_time, batch.end_time, batch.staff_member_id
        groups[key].append(batch)

    aliases = defaultdict(list)
    for (title, _, starts, _, _), rows in groups.items():
        rows.sort(key=lambda row: (row.day_of_week, row.id))
        days = ", ".join(WEEKDAYS[row.day_of_week] for row in rows)
        display = starts.strftime("%I:%M %p").lstrip("0")
        short = display.replace(":00 ", " ")
        for alias in {
            f"{title} · {days} · {display}", f"{title} {display}", f"{title} {short}",
            f"{title} {starts:%H:%M}",
        }:
            aliases[alias.casefold()].append(rows)
        for row in rows:
            old_name = f"{title} {WEEKDAYS[row.day_of_week]} {starts:%H:%M}"
            aliases[old_name.casefold()].append([row])
    return aliases


async def build_preview(db, merchant, headers, raw, override, now):
    mapping = clean_mapping(headers, override)
    if mapping["name"] is None or mapping["phone"] is None:
        return mapping, [], [{"row": 1, "message": "Choose the Name and Phone columns."}]
    offers = {}
    for offer in await db.scalars(
        select(PlanOffer).where(
            PlanOffer.merchant_id == merchant.id,
            PlanOffer.is_active.is_(True),
        )
    ):
        offers.setdefault(offer.name.strip().casefold(), []).append(offer)
    batch_rows = (
        await db.execute(
            select(BatchSchedule, Service.title)
            .join(
                Service,
                (Service.id == BatchSchedule.service_id)
                & (Service.merchant_id == BatchSchedule.merchant_id),
            )
            .where(
                BatchSchedule.merchant_id == merchant.id,
                BatchSchedule.is_active.is_(True),
                BatchSchedule.one_off_date.is_(None),
            )
        )
    ).all()
    batches = batch_aliases(batch_rows)
    services = {}
    for offer_id, service_id in (
        await db.execute(
            select(
                PlanOfferService.plan_offer_id,
                PlanOfferService.service_id,
            ).where(PlanOfferService.merchant_id == merchant.id)
        )
    ).all():
        services.setdefault(offer_id, set()).add(service_id)
    ready, rejected = [], []
    seen = set()
    for number, cells in enumerate(raw, start=2):
        values = {
            field: cells[index] if index is not None and index < len(cells) else None
            for field, index in mapping.items()
        }
        if not any(value not in (None, "") for value in values.values()):
            continue
        if is_clinic(merchant):
            values["note"] = None
        try:
            if UncachedFormula in values.values():
                raise ValueError("replace formulas without a saved value with plain values")
            name = str(values["name"] or "").strip()
            person = str(values["person"] or name).strip()
            note = str(values["note"] or "").strip() or None
            if not name or not person or max(len(name), len(person)) > 160:
                raise ValueError("enter a name of at most 160 characters")
            if note and len(note) > 500:
                raise ValueError("a note may have at most 500 characters")
            try:
                phone = normalize_phone_number(str(values["phone"] or "").strip())
            except ValueError as exc:
                digits = sum(char.isdecimal() for char in str(values["phone"] or ""))
                raise ValueError(f"phone number has {digits} digits or is not valid") from exc
            offer_name = str(values["plan"] or "").strip()
            options = offers.get(offer_name.casefold(), [])
            if offer_name and len(options) != 1:
                raise ValueError("choose an existing unambiguous plan, or create it in Plans")
            offer = options[0] if options else None
            batch_label = str(values["batch"] or "").strip()
            batch_options = batches.get(batch_label.casefold(), [])
            if len(batch_options) > 1:
                raise ValueError("more than one batch matches. Use the full batch name.")
            selected_batches = batch_options[0] if batch_options else []
            if batch_label and (
                not selected_batches
                or not offer
                or offer.kind != "MONTHLY"
                or selected_batches[0].service_id not in services.get(offer.id, set())
            ):
                raise ValueError("choose an existing recurring batch covered by the monthly plan")
            paid_till = parse_date(values["paid_till"])
            last_visit = parse_date(values["last_visit"])
            left = values["sessions_left"]
            remaining = None
            if left not in (None, ""):
                try:
                    remaining = int(str(left))
                except (TypeError, ValueError):
                    raise ValueError("sessions left must be a number.") from None
            if remaining is not None and (
                not offer or offer.kind != "SESSIONS" or not 0 <= remaining <= 200
            ):
                raise ValueError("sessions left needs a session plan and a number from 0 to 200")
            fee = Decimal(str(values["fee"])) if values["fee"] not in (None, "") else None
            if fee is not None and (
                not offer
                or not fee.is_finite()
                or not 0 < fee <= Decimal("9999999999.99")
                or fee != fee.quantize(Decimal(".01"))
            ):
                raise ValueError("enter a valid fee for an existing plan")
            key = (phone, person.casefold(), offer.id if offer else None)
            if key in seen:
                raise ValueError("this person and plan already appear in this file")
            seen.add(key)
        except InvalidOperation:
            rejected.append({"row": number, "message": "Enter a valid fee."})
            continue
        except ValueError as exc:
            rejected.append({"row": number, "message": str(exc)})
            continue
        ready.append(
            {
                "row": number,
                "name": name,
                "phone": phone,
                "person": person,
                "note": note,
                "offer": offer,
                "batches": selected_batches,
                "plan_name": offer_name,
                "batch_name": batch_label,
                "paid_till": paid_till,
                "last_visit": last_visit,
                "left": remaining,
                "fee": fee,
            }
        )
    ready, problems = await check_import_rows(db, merchant, ready, now)
    return mapping, ready, sorted(rejected + problems, key=lambda row: row["row"])


async def check_import_rows(db, merchant, rows, now):
    household = defaultdict(set)
    existing = {}
    plan_batches = defaultdict(set)
    numbers = {row["phone"] for row in rows}
    if not numbers:
        return [], []
    for phone, person in await db.execute(select(Customer.phone_number, Person).join(
        Person, (Person.customer_id == Customer.id) & (Person.merchant_id == Customer.merchant_id),
    ).where(
        Customer.merchant_id == merchant.id, Customer.phone_number.in_(numbers),
        Person.is_active.is_(True),
    )):
        household[phone].add(person.name.casefold())
        existing[phone, person.name.casefold()] = person.id

    batch_ids = {batch.id for row in rows for batch in row["batches"]}
    today = business_date(merchant, now)
    end = max(today + timedelta(days=6), booking_window_end(merchant, now))
    booked, enrolments = {}, {}
    dates = {}
    used = defaultdict(set)
    if batch_ids:
        booked, enrolments = await class_capacity_calendar(
            db, merchant.id, batch_ids, (today, end), now, exclude_plan_id=None,
        )
        exceptions = defaultdict(list)
        for exception in await db.scalars(select(ScheduleException).where(
            ScheduleException.merchant_id == merchant.id, ScheduleException.is_active.is_(True),
            ScheduleException.booking_date.between(today, end),
        ).order_by(ScheduleException.id)):
            exceptions[exception.booking_date].append(exception)
        for batch in {batch.id: batch for row in rows for batch in row["batches"]}.values():
            day = today + timedelta(days=(batch.day_of_week - (today.weekday() + 1) % 7) % 7)
            checked = []
            while day <= end:
                session = resolve_session(batch, day, exceptions[day])
                if session and (not checked or (batch.id, day) in booked):
                    checked.append((day, session.max_capacity))
                day += timedelta(days=7)
            dates[batch.id] = checked
        for person_id, offer_id, batch_id in await db.execute(select(
            ClientPlan.person_id, ClientPlan.plan_offer_id, PlanBatch.batch_schedule_id,
        ).join(PlanBatch, (PlanBatch.client_plan_id == ClientPlan.id)
              & (PlanBatch.merchant_id == ClientPlan.merchant_id)).where(
            ClientPlan.merchant_id == merchant.id, ClientPlan.status == "ACTIVE",
            ClientPlan.person_id.in_(list(existing.values())),
            PlanBatch.batch_schedule_id.in_(batch_ids), PlanBatch.to_date.is_(None),
        )):
            plan_batches[person_id, offer_id].add(batch_id)

    accepted, problems = [], []
    for row in rows:
        phone, person = row["phone"], row["person"].casefold()
        names = household[phone]
        if person not in names and not household_has_room(len(names)):
            problems.append({
                "row": row["row"],
                "message": f"This phone number already has {MAX_ACTIVE_PEOPLE} people.",
            })
            continue
        claimed = []
        offer = row["offer"]
        already = plan_batches[existing.get((phone, person)), offer.id] if offer else set()
        for batch in row["batches"]:
            if batch.id in already:
                continue
            if not dates[batch.id]:
                claimed = None
                break
            for day, capacity in dates[batch.id]:
                key = batch.id, day
                students = {
                    plan_id for begins, ends, plan_id in enrolments[batch.id]
                    if begins <= day and (ends is None or day <= ends)
                }
                if booked.get(key, 0) + len(students) + len(used[key]) >= capacity:
                    claimed = None
                    break
                claimed.append(key)
            if claimed is None:
                break
        if claimed is None:
            problems.append({
                "row": row["row"], "message": "This class is full. Choose another batch.",
            })
            continue
        for key in claimed:
            used[key].add((phone, person, row["offer"].id))
        names.add(person)
        accepted.append(row)
    return accepted, problems


async def write_import(db, merchant, identifier, now, ready, permission):
    identifiers = {row["phone"] for row in ready}
    people = {}
    clients = {
        row.phone_number: row
        for row in await db.scalars(
            select(Customer).where(
                Customer.merchant_id == merchant.id,
                Customer.phone_number.in_(identifiers),
            )
        )
    }
    existing = list(
        await db.scalars(
            select(Person).where(
                Person.merchant_id == merchant.id,
                Person.customer_id.in_([x.id for x in clients.values()]),
                Person.is_active.is_(True),
            )
        )
    )
    people.update({(row.customer_id, row.name.casefold()): row for row in existing})
    active_counts = defaultdict(int)
    for row in existing:
        active_counts[row.customer_id] += 1
    plans = {
        (row.person_id, row.plan_offer_id): row
        for row in await db.scalars(
            select(ClientPlan)
            .where(
                ClientPlan.merchant_id == merchant.id,
                ClientPlan.person_id.in_([x.id for x in existing]),
                ClientPlan.status == "ACTIVE",
            )
            .order_by(ClientPlan.created_at, ClientPlan.id),
        )
    }
    added = updated = 0
    today = business_date(merchant, now)
    for row in ready:
        if (client := clients.get(row["phone"])) is None:
            client = Customer(
                merchant_id=merchant.id, phone_number=row["phone"], full_name=row["name"]
            )
            db.add(client)
            clients[row["phone"]] = client
            await db.flush()
        if row["last_visit"]:
            client.last_visit_date = max(client.last_visit_date or date.min, row["last_visit"])
        if permission and not client.messages_stopped_at:
            client.messages_ok_at, client.messages_ok_version = now, "import-1"
        key = (client.id, row["person"].casefold())
        if (person := people.get(key)) is None:
            require_household_room(active_counts.get(client.id, 0))
            active_counts[client.id] = active_counts.get(client.id, 0) + 1
            person = Person(merchant_id=merchant.id, customer_id=client.id, name=row["person"])
            db.add(person)
            await db.flush()
            people[key] = person
            added += 1
        else:
            updated += 1
        if row["note"] is not None:
            person.notes = row["note"]
        if offer := row["offer"]:
            plan_key = (person.id, offer.id)
            plan = plans.get(plan_key)
            if plan is None:
                start = min(today, row["paid_till"] or today)
                plan, _ = await snapshot_plan(db, offer, person, start, "IMPORT")
                activate_without_payment(plan)
                plans[plan_key] = plan
            if row["paid_till"] and plan.kind == "MONTHLY":
                plan.paid_till = row["paid_till"]
            if row["fee"] is not None:
                plan.price = row["fee"]
            if row["left"] is not None:
                used = await db.scalar(
                    select(func.coalesce(func.sum(PlanUse.sessions), 0)).where(
                        PlanUse.merchant_id == merchant.id,
                        PlanUse.client_plan_id == plan.id,
                    )
                )
                plan.sessions_total = max(0, used + row["left"])
            selected = row["batches"]
            if selected:
                assigned = set(await db.scalars(select(PlanBatch.batch_schedule_id).where(
                    PlanBatch.merchant_id == merchant.id, PlanBatch.client_plan_id == plan.id,
                    PlanBatch.to_date.is_(None),
                    PlanBatch.batch_schedule_id.in_([batch.id for batch in selected]),
                )))
                remaining = [batch for batch in selected if batch.id not in assigned]
                if remaining:
                    try:
                        await add_batches(db, merchant, plan, [remaining[0].service_id],
                                          [batch.id for batch in remaining], today, now)
                    except AppError as error:
                        if error.code not in {"BATCH_FULL", "INVALID_BATCH"}:
                            raise
                        raise AppError(
                            error.code,
                            f"Row {row['row']}: this class is full. Choose another batch.",
                            409,
                        ) from None
    record = ImportRun(
        merchant_id=merchant.id,
        request_id=identifier,
        kind="CLIENTS",
        rows_created=added,
        rows_updated=updated,
    )
    db.add(record)
    await db.flush()
    return record
