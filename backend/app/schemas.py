"""校验登录、草稿区间和订单乘客等 HTTP 请求参数。"""

from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, model_validator

from .identity import normalize_id_number

SeatClass = Literal['second', 'first']
TicketType = Literal['adult', 'student', 'military', 'child', 'free_child']
DemoId = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r'^DEMO[0-9]{6}$')]
IdNumber = Annotated[str, StringConstraints(max_length=32), AfterValidator(normalize_id_number)]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class LoginInput(BaseModel):
    id_number: IdNumber
    password: str = Field(min_length=1, max_length=128)


class RegisterInput(LoginInput):
    display_name: DisplayName
    password: str = Field(min_length=8, max_length=128)


class ProfileInput(BaseModel):
    display_name: DisplayName


class DraftInput(BaseModel):
    run_id: int = Field(gt=0)
    from_seq: int = Field(gt=0)
    to_seq: int = Field(gt=0)
    seat_class: SeatClass

    @model_validator(mode='after')
    def check_stop_order(self):
        if self.from_seq >= self.to_seq:
            raise ValueError('出发站必须位于到达站之前')
        return self


class PassengerInput(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=40)]
    demo_id: DemoId
    ticket_type: TicketType = 'adult'
    birth_date: date | None = None
    entitlement_confirmed: bool = False


class SubmitInput(BaseModel):
    passengers: list[PassengerInput] = Field(min_length=1, max_length=5)
    insurance: bool = False
    seat_class: SeatClass | None = None
    pay_now: bool = True

    @model_validator(mode='after')
    def unique_passengers(self):
        if len({p.demo_id for p in self.passengers}) != len(self.passengers):
            raise ValueError('同一订单的乘客编号不能重复')
        return self
