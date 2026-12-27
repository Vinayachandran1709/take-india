from datetime import date, time
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


class ExceptionDraft(BaseModel):
    kind: Literal[
        "CANCEL_SESSION", "CHANGE_SESSION", "EXTRA_SESSION",
        "BLOCK_DAY", "STAFF_OFF", "BLOCK_HOURS",
    ]
    booking_date: date
    service_id: UUID | None = None
    batch_schedule_id: UUID | None = None
    staff_member_id: UUID | None = None
    new_staff_member_id: UUID | None = None
    replace_teacher: bool = False
    start_time: time | None = None
    end_time: time | None = None
    max_capacity: int | None = Field(default=None, gt=0, le=2_147_483_647)
    reason: str | None = Field(default=None, max_length=300)

    @field_validator("start_time", "end_time")
    @classmethod
    def local_time_only(cls, value):
        if value is not None and value.tzinfo is not None:
            raise ValueError("Use a local time without a timezone offset")
        return value

    @model_validator(mode="after")
    def validate_kind(self):
        if (self.start_time is None) != (self.end_time is None):
            raise ValueError("Set both start and end time")
        if self.start_time is not None and self.start_time >= self.end_time:
            raise ValueError("Start must be before end on the same day")
        if self.kind in {"CANCEL_SESSION", "CHANGE_SESSION"} and not self.batch_schedule_id:
            raise ValueError("Choose the class session")
        if self.kind == "EXTRA_SESSION" and (
            not self.service_id or not self.start_time or not self.max_capacity
        ):
            raise ValueError("Extra sessions need a class service, time and capacity")
        if self.kind == "STAFF_OFF" and self.staff_member_id is None:
            raise ValueError("Choose the staff member")
        if self.kind == "BLOCK_HOURS" and (self.start_time is None or any((
            self.service_id, self.batch_schedule_id, self.staff_member_id,
            self.new_staff_member_id, self.max_capacity, self.replace_teacher,
        ))):
            raise ValueError("Closed hours need a start and end time for the whole business")
        if self.kind == "BLOCK_DAY" and any((self.service_id, self.batch_schedule_id,
                                             self.staff_member_id, self.start_time,
                                             self.new_staff_member_id, self.max_capacity,
                                             self.replace_teacher)):
            raise ValueError("Block day applies to the entire business day")
        if self.kind == "STAFF_OFF" and any((self.service_id, self.batch_schedule_id,
                                             self.new_staff_member_id, self.max_capacity,
                                             self.replace_teacher)):
            raise ValueError("Staff off accepts a staff member and optional time window")
        if self.kind in {"CANCEL_SESSION", "CHANGE_SESSION", "EXTRA_SESSION"}:
            if self.staff_member_id is not None:
                raise ValueError("Use the class teacher setting for session changes")
        if self.kind == "CANCEL_SESSION" and any((self.start_time, self.max_capacity,
                                                  self.new_staff_member_id, self.replace_teacher)):
            raise ValueError("Cancellation does not accept replacement session details")
        if self.kind == "CHANGE_SESSION" and self.new_staff_member_id and not self.replace_teacher:
            raise ValueError("Confirm that the teacher is being changed")
        if self.kind == "CHANGE_SESSION" and not any((self.start_time, self.max_capacity,
                                                      self.replace_teacher)):
            raise ValueError("Choose a time, capacity or teacher change")
        return self


class ExceptionOperation(BaseModel):
    request_id: UUID
    action: Literal["create", "replace", "remove"] = "create"
    target_id: UUID | None = None
    draft: ExceptionDraft | None = None

    @model_validator(mode="after")
    def required_fields(self):
        if self.action == "create" and self.target_id is not None:
            raise ValueError("Use replace or remove for an existing exception")
        if self.action != "create" and self.target_id is None:
            raise ValueError("Choose the existing exception")
        if self.action != "remove" and self.draft is None:
            raise ValueError("An exception definition is required")
        return self


class ExceptionConfirmation(BaseModel):
    operation: ExceptionOperation
    preview_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    confirm_cancellations: Literal[True]
