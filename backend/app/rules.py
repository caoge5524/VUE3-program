"""统一铁路日历时间、席别名称和以整数分为单位的订单计价。"""

from datetime import UTC, date, datetime, timedelta, timezone

from .schemas import PassengerInput

RAILWAY_TIME = timezone(timedelta(hours=8), 'Asia/Shanghai')
SEATS = {'second': '二等座', 'first': '一等座'}
INSURANCE_FEN = 300
TICKET_RATES = {'adult': 100, 'student': 75, 'military': 50, 'child': 50, 'free_child': 0}


def utc_now() -> datetime:
    """MySQL DATETIME 不带时区，业务截止时间统一写为 UTC。"""
    return datetime.now(UTC).replace(tzinfo=None)


def railway_today():
    return datetime.now(RAILWAY_TIME).date()


def railway_iso(value: datetime | None) -> str | None:
    return value.replace(tzinfo=RAILWAY_TIME).isoformat() if value else None


def utc_iso(value: datetime) -> str:
    return value.replace(tzinfo=UTC).isoformat()


def pricing_policy() -> dict:
    return {
        'insurance_fen_per_person': INSURANCE_FEN,
        'ticket_rates': TICKET_RATES,
    }


def validate_party(passengers: list[PassengerInput], travel_date: date) -> int:
    adults = children = free_children = 0
    for passenger in passengers:
        ticket = passenger.ticket_type
        birth = passenger.birth_date
        if birth is not None and birth > travel_date:
            raise ValueError('出生日期不能晚于乘车日期')
        age = (travel_date.year - birth.year - ((travel_date.month, travel_date.day) < (birth.month, birth.day))
               if birth is not None else None)
        if ticket == 'free_child':
            if age is None or age >= 6:
                raise ValueError('免费乘车儿童须在乘车日未满6周岁且不单独占座')
            free_children += 1
        if ticket in ('child', 'free_child'):
            if age is None or age >= 14:
                raise ValueError('儿童优惠票适用于未满14周岁的儿童')
            children += 1
        elif age is not None and age < 14:
            raise ValueError('未满14周岁的乘客请选择儿童票或申报免费乘车儿童')
        elif age is not None and age >= 18:
            adults += 1
        if ticket in ('student', 'military') and not passenger.entitlement_confirmed:
            raise ValueError('请确认学生优惠或持证优待资格')
    if children and not adults:
        raise ValueError('儿童须与同一订单中至少一名已填写出生日期的持票成年人同行')
    if free_children > adults:
        raise ValueError('每名持票成年人最多申报一名不占座的未满6周岁儿童，超出人数请购买儿童优惠票')
    return len(passengers) - free_children


def passenger_fare(fare_fen: int, ticket_type: str) -> int:
    return (fare_fen * TICKET_RATES[ticket_type] + 50) // 100


def price_order(fares: list[int], paid_seats: int, insurance: bool) -> dict:
    ticket = sum(fares)
    premium = INSURANCE_FEN * paid_seats if insurance else 0
    return {
        'ticket_fen': ticket,
        'insurance_fen': premium,
        'discount_fen': 0,
        'total_fen': ticket + premium,
    }
