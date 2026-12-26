"""Business answers visible on the storefront and in the owner editor."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, RootModel, model_validator


class PublicFaq(BaseModel):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)

    question: str = Field(min_length=3, max_length=120)
    answer: str = Field(min_length=2, max_length=500)


class Faq(PublicFaq):
    is_active: bool


class FaqList(RootModel[Annotated[list[Faq], Field(max_length=12)]]):
    @model_validator(mode="after")
    def unique_questions(self):
        questions = {item.question.casefold() for item in self.root}
        if len(questions) != len(self.root):
            raise ValueError("Use each question only once.")
        return self
