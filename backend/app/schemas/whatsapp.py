from typing import Annotated

from pydantic import BaseModel, StringConstraints

MetaNumber = Annotated[str, StringConstraints(pattern=r"^\d{3,40}$")]


class WhatsAppCode(BaseModel):
    """What Meta's window gave to the owner's browser."""

    code: Annotated[str, StringConstraints(min_length=5, max_length=2000)]
    account_id: MetaNumber
    phone_number_id: MetaNumber | None = None
