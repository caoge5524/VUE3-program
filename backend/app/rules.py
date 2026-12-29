"""统一铁路日历时间、席别名称和以整数分为单位的订单计价。"""

from datetime import UTC, datetime, timedelta, timezone

RAILWAY_TIME = timezone(timedelta(hours=8), 'Asia/Shanghai')
SEATS = {'second': '二等座', 'first': '一等座'}
INSURANCE_FEN = 300
DISCOUNT_MIN_FEN = 10_000
DISCOUNT_FEN = 1_000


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
        'discount_min_fen': DISCOUNT_MIN_FEN,
        'discount_fen': DISCOUNT_FEN,
    }


def price_order(fare_fen: int, passenger_count: int, insurance: bool) -> dict:
    ticket = fare_fen * passenger_count
    premium = INSURANCE_FEN * passenger_count if insurance else 0
    discount = DISCOUNT_FEN if ticket >= DISCOUNT_MIN_FEN else 0
    return {
        'ticket_fen': ticket,
        'insurance_fen': premium,
        'discount_fen': discount,
        'total_fen': max(0, ticket + premium - discount),
    }
