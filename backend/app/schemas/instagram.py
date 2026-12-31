"""The owner's Instagram auto DM form."""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

from app.services.instagram_words import tokens


class InstagramCode(BaseModel):
    code: str = Field(min_length=1, max_length=2000)
    state: str = Field(min_length=1, max_length=200)


class AutoDmSwitch(BaseModel):
    is_active: bool


class AutoDmForm(AutoDmSwitch):
    model_config = ConfigDict(str_strip_whitespace=True)

    media_id: str | None = Field(default=None, pattern=r"^\d{1,40}$")
    media_url: HttpUrl | None = None
    words: list[Annotated[str, Field(min_length=1, max_length=30)]] = Field(max_length=5)
    any_comment: bool = False
    service_id: UUID | None = None
    dm_text: str = Field(min_length=2, max_length=900)
    reply_text: str | None = Field(default=None, min_length=1, max_length=300)

    @field_validator("words")
    @classmethod
    def clean_words(cls, value):
        found = {}
        for word in value:
            key = " ".join(tokens(word))
            if not key:
                raise ValueError("Use letters or numbers in each word.")
            found.setdefault(key, word)
        return list(found.values())

    @field_validator("media_url")
    @classmethod
    def instagram_address(cls, value):
        if value is not None and (
            value.scheme != "https" or value.host not in {"www.instagram.com", "instagram.com"}
            or len(str(value)) > 300
        ):
            raise ValueError("Choose the post again.")
        return value

    @model_validator(mode="after")
    def words_or_any(self):
        if self.any_comment:
            self.words = []
        elif not self.words:
            raise ValueError("Add a word, or choose any comment.")
        if self.media_id is None:
            self.media_url = None
        return self
