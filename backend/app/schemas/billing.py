"""Public billing response contracts. Secret credentials never appear here."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class BillingSummary(BaseModel):
    subscription_amount_paise: int | None = None
    new_plan_amount_paise: int = 199900
    effective_status: str
    trial_ends_at: datetime | None
    days_left: int
    current_period_end: datetime | None
    grace_ends_at: datetime | None
    cancel_at_period_end: bool
    has_subscription: bool
    locked: bool
    manual_access_until: date | None = None
    authorization_confirmed: bool
    processing: bool


class BillingPaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    razorpay_payment_id: str
    amount_paise: int
    currency: str
    status: str
    paid_at: datetime | None


class BillingDetail(BaseModel):
    summary: BillingSummary
    payments: list[BillingPaymentOut]


class SubscribeResponse(BaseModel):
    amount_paise: int = 199900
    subscription_id: str
    key_id: str


class ConfirmRequest(BaseModel):
    razorpay_payment_id: str = Field(pattern=r"^pay_[A-Za-z0-9]+$", max_length=80)
    razorpay_subscription_id: str = Field(pattern=r"^sub_[A-Za-z0-9]+$", max_length=80)
    razorpay_signature: str = Field(pattern=r"^[a-fA-F0-9]{64}$")


class BillingActionResponse(BaseModel):
    status: str
