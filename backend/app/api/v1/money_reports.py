import csv
import io
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Query, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, func, select

from app.api.dependencies import CurrentClock, CurrentMerchant, DatabaseSession
from app.api.v1.operations import csv_cell
from app.models import Booking, ClientPlan, Customer, MoneyEntry, Service
from app.services.money_reports import (
    REPORT_NOTICE,
    day_money,
    ledger_filter,
    month_bounds,
    month_money,
)
from app.services.quick_add import business_date

router = APIRouter(prefix="/merchants/me/money", tags=["owner money"])
Month = Annotated[str | None, Query(pattern=r"^(?:19|20)[0-9]{2}-(?:0[1-9]|1[0-2])$")]


def month_date(value, today):
    return date.fromisoformat(value + "-01") if value else today


@router.get("/day")
async def day_report(
    merchant: CurrentMerchant,
    db: DatabaseSession,
    response: Response,
    clock: CurrentClock,
    chosen: Annotated[date | None, Query(alias="date")] = None,
):
    response.headers["Cache-Control"] = "no-store"
    return await day_money(db, merchant.id, chosen or business_date(merchant, clock()))


@router.get("/month")
async def month_report(
    merchant: CurrentMerchant,
    db: DatabaseSession,
    response: Response,
    clock: CurrentClock,
    month: Month = None,
):
    response.headers["Cache-Control"] = "no-store"
    now = clock()
    today = business_date(merchant, now)
    first, _ = month_bounds(month_date(month, today))
    return {
        "month": f"{first:%Y-%m}",
        "current": await month_money(db, merchant.id, first, now, today),
        "last_month": await month_money(db, merchant.id, first - timedelta(days=1), now, today),
        "notice": REPORT_NOTICE,
    }


METHOD_NAMES = {"UPI": "UPI", "CASH": "Cash", "CARD": "Card", "OTHER": "Other"}


@router.get("/month.csv")
async def download_report(
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    month: Month = None,
):
    first, last = month_bounds(month_date(month, business_date(merchant, clock())))
    query = (
        select(
            MoneyEntry.received_on,
            Customer.full_name,
            func.coalesce(Booking.service_title, Service.title, ClientPlan.name),
            MoneyEntry.amount,
            MoneyEntry.method,
            MoneyEntry.kind,
        )
        .outerjoin(
            Booking,
            and_(
                Booking.id == MoneyEntry.booking_id, Booking.merchant_id == MoneyEntry.merchant_id
            ),
        )
        .outerjoin(
            Service,
            and_(Service.id == Booking.service_id, Service.merchant_id == Booking.merchant_id),
        )
        .outerjoin(
            ClientPlan,
            and_(
                ClientPlan.id == MoneyEntry.client_plan_id,
                ClientPlan.merchant_id == MoneyEntry.merchant_id,
            ),
        )
        .join(
            Customer,
            and_(
                Customer.id == func.coalesce(Booking.customer_id, ClientPlan.customer_id),
                Customer.merchant_id == MoneyEntry.merchant_id,
            ),
        )
        .where(*ledger_filter(merchant.id, first, last))
        .order_by(
            MoneyEntry.received_on,
            MoneyEntry.id,
        )
        .execution_options(yield_per=500)
    )

    async def content():
        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer, quoting=csv.QUOTE_ALL)
        writer.writerow(["Date", "Client", "Service or plan", "Amount", "Method", "Kind"])
        yield buffer.getvalue()
        result = await db.stream(query)
        try:
            async for day, name, detail, amount, method, kind in result:
                buffer.seek(0)
                buffer.truncate(0)
                writer.writerow(
                    [
                        csv_cell(day),
                        csv_cell(name),
                        csv_cell(detail),
                        str(amount),
                        METHOD_NAMES.get(method, "Other"),
                        csv_cell(kind),
                    ]
                )
                yield buffer.getvalue()
        finally:
            await result.close()

    return StreamingResponse(
        content(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'attachment; filename="money-{first:%Y-%m}.csv"',
        },
    )
