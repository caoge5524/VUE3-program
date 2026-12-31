"""创建订单草稿，保存待支付订单，并在模拟支付时原子扣减区段库存。"""

from datetime import date, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from .auth import AuthUser, Db
from .catalog import seat_offer, station_location
from .models import Draft, Inventory, Order, OrderPassenger, Run, RunStop, Schedule, Station
from .rules import passenger_fare, price_order, pricing_policy, railway_iso, railway_today, utc_iso, utc_now, validate_party
from .schemas import DraftInput, SubmitInput

router = APIRouter(tags=['booking'])
DRAFT_LIFETIME = timedelta(minutes=15)
ORDER_PAGE_SIZE = 12


def ensure_bookable_date(travel_date: date):
    if travel_date < railway_today():
        raise HTTPException(409, '乘车日期已过，仅可预订今天及以后的车票')


def interval(run_id: int, start: int, end: int, seat_class: str):
    """按站序选取从上车站到下车站之前的全部相邻区段。"""
    return select(Inventory).where(
        Inventory.run_id == run_id, Inventory.seat_class == seat_class,
        Inventory.segment_seq >= start, Inventory.segment_seq < end,
    ).order_by(Inventory.segment_seq)


async def get_draft(db: Db, draft_id: UUID, user: AuthUser, *, lock: bool = False) -> Draft:
    statement = select(Draft).where(Draft.id == str(draft_id), Draft.user_id == user.id)
    if lock:
        statement = statement.with_for_update()
    draft = await db.scalar(statement)
    if not draft:
        raise HTTPException(404, '订单草稿不存在')
    return draft


async def trip_info(db: Db, run_id: int, start: int, end: int) -> dict:
    rows = (await db.execute(
        select(RunStop, Station, Schedule).join(Station, Station.id == RunStop.station_id)
        .join(Run, Run.id == RunStop.run_id).join(Schedule, Schedule.id == Run.schedule_id)
        .where(RunStop.run_id == run_id, RunStop.seq.in_([start, end])).order_by(RunStop.seq)
    )).all()
    if len(rows) != 2 or rows[0][0].departure_at is None or rows[1][0].arrival_at is None:
        raise HTTPException(404, '该乘车区间不存在')
    (departure, origin, schedule), (arrival, destination, _) = rows
    return trip_summary(run_id, schedule, departure, origin, arrival, destination)


def trip_summary(run_id, schedule, departure, origin, arrival, destination):
    return {
        'run_id': run_id, 'code': schedule.code, 'source_label': schedule.source_label,
        'origin': origin.name, 'origin_id': origin.id,
        'destination': destination.name, 'destination_id': destination.id,
        'departure_at': railway_iso(departure.departure_at), 'arrival_at': railway_iso(arrival.arrival_at),
    }


def owned_orders(user: AuthUser):
    return select(Order, Draft).join(Draft, Draft.id == Order.draft_id).where(Draft.user_id == user.id)


async def get_order(db: Db, order_id: UUID, user: AuthUser) -> tuple[Order, Draft]:
    row = (await db.execute(owned_orders(user).where(
        Order.id == str(order_id), Order.paid_at.is_not(None),
    ))).one_or_none()
    if row is None:
        raise HTTPException(404, '订单不存在')
    return row[0], row[1]


async def order_info(db: Db, order: Order) -> dict:
    passengers = (await db.scalars(select(OrderPassenger).where(OrderPassenger.order_id == order.id)
                                   .order_by(OrderPassenger.position))).all()
    return {
        'id': order.id, 'created_at': utc_iso(order.created_at),
        'paid_at': utc_iso(order.paid_at) if order.paid_at else None,
        'ticket_fen': order.ticket_fen, 'insurance_fen': order.insurance_fen,
        'discount_fen': order.discount_fen, 'total_fen': order.total_fen,
        'passengers': [{'name': passenger.name, 'demo_id_tail': passenger.demo_id_tail,
                        'ticket_type': passenger.ticket_type, 'ticket_fen': passenger.ticket_fen}
                       for passenger in passengers],
    }


@router.get('/orders')
async def list_orders(db: Db, user: AuthUser, page: int = Query(1, ge=1)):
    return await order_page(db, owned_orders(user).where(Order.paid_at.is_not(None)), page)


@router.get('/pending-orders')
async def list_pending_orders(db: Db, user: AuthUser, page: int = Query(1, ge=1)):
    result = await order_page(db, owned_orders(user).where(Order.paid_at.is_(None)), page)
    result['railway_today'] = railway_today().isoformat()
    return result


async def order_page(db: Db, owned, page: int):
    total = await db.scalar(select(func.count()).select_from(owned.subquery()))
    offset = (page - 1) * ORDER_PAGE_SIZE
    if offset >= total:
        return {'items': [], 'total': total, 'page_size': ORDER_PAGE_SIZE}
    departure, arrival = aliased(RunStop), aliased(RunStop)
    origin, destination = aliased(Station), aliased(Station)
    rows = (await db.execute(
        owned.add_columns(Schedule, departure, origin, arrival, destination)
        .join(Run, Run.id == Draft.run_id).join(Schedule, Schedule.id == Run.schedule_id)
        .join(departure, (departure.run_id == Draft.run_id) & (departure.seq == Draft.from_seq))
        .join(origin, origin.id == departure.station_id)
        .join(arrival, (arrival.run_id == Draft.run_id) & (arrival.seq == Draft.to_seq))
        .join(destination, destination.id == arrival.station_id)
        .order_by(func.coalesce(Order.paid_at, Order.created_at).desc(), Order.id.desc()).limit(ORDER_PAGE_SIZE)
        .offset(offset)
    )).all()
    return {
        'items': [{
            'id': order.id, 'created_at': utc_iso(order.created_at), 'total_fen': order.total_fen,
            'seat_class': draft.seat_class,
            'trip': trip_summary(draft.run_id, schedule, departure, origin, arrival, destination),
        } for order, draft, schedule, departure, origin, arrival, destination in rows],
        'total': total, 'page_size': ORDER_PAGE_SIZE,
    }


@router.get('/orders/{order_id}')
async def read_order(order_id: UUID, db: Db, user: AuthUser):
    order, draft = await get_order(db, order_id, user)
    return {
        **await order_info(db, order), 'seat_class': draft.seat_class,
        'trip': await trip_info(db, draft.run_id, draft.from_seq, draft.to_seq),
    }


@router.get('/orders/{order_id}/route')
async def order_route(order_id: UUID, db: Db, user: AuthUser):
    _, draft = await get_order(db, order_id, user)
    trip = await trip_info(db, draft.run_id, draft.from_seq, draft.to_seq)
    rows = (await db.execute(
        select(RunStop, Station).join(Station, Station.id == RunStop.station_id)
        .where(RunStop.run_id == draft.run_id, RunStop.seq.between(draft.from_seq, draft.to_seq))
        .order_by(RunStop.seq)
    )).all()
    return {
        'trip': trip,
        'stops': [{
            'seq': stop.seq, 'name': station.name, 'code': station.code, 'coordinates': station_location(station),
            'arrival_at': railway_iso(stop.arrival_at), 'departure_at': railway_iso(stop.departure_at),
        } for stop, station in rows],
    }


@router.post('/booking-drafts', status_code=201)
async def create_draft(payload: DraftInput, db: Db, user: AuthUser):
    trip = await trip_info(db, payload.run_id, payload.from_seq, payload.to_seq)
    stock = (await db.scalars(interval(payload.run_id, payload.from_seq, payload.to_seq, payload.seat_class))).all()
    ensure_bookable_date(datetime.fromisoformat(trip['departure_at']).date())
    if len(stock) != payload.to_seq - payload.from_seq or any(row.remaining <= 0 for row in stock):
        raise HTTPException(409, '该席别余票不足')
    draft = Draft(id=str(uuid4()), user_id=user.id, expires_at=utc_now() + DRAFT_LIFETIME, **payload.model_dump())
    db.add(draft)
    await db.commit()
    return {'id': draft.id, 'expires_at': utc_iso(draft.expires_at)}


@router.get('/booking-drafts/{draft_id}')
async def read_draft(draft_id: UUID, db: Db, user: AuthUser):
    draft = await get_draft(db, draft_id, user)
    trip = await trip_info(db, draft.run_id, draft.from_seq, draft.to_seq)
    order = await db.scalar(select(Order).where(Order.draft_id == draft.id))
    rows = (await db.scalars(select(Inventory).where(
        Inventory.run_id == draft.run_id, Inventory.segment_seq >= draft.from_seq,
        Inventory.segment_seq < draft.to_seq,
    ).order_by(Inventory.seat_class, Inventory.segment_seq))).all()
    by_seat = {}
    for row in rows:
        by_seat.setdefault(row.seat_class, []).append(row)
    return {
        'id': draft.id, 'trip': trip, 'seat_class': draft.seat_class,
        'expires_at': utc_iso(draft.expires_at), 'server_time': utc_iso(utc_now()),
        'pricing': pricing_policy(),
        'seats': [seat_offer(kind, min(row.remaining for row in group), sum(row.fare_fen for row in group))
                  for kind, group in by_seat.items() if len(group) == draft.to_seq - draft.from_seq],
        'order': await order_info(db, order) if order else None,
    }


@router.post('/booking-drafts/{draft_id}/submit')
async def submit(draft_id: UUID, payload: SubmitInput, db: Db, user: AuthUser):
    # 同一草稿的提交先在草稿行上串行化，后续重试读取前一次订单。
    draft = await get_draft(db, draft_id, user, lock=True)
    existing = await db.scalar(select(Order).where(Order.draft_id == draft.id))
    if existing:
        receipt = await order_info(db, existing)
        await db.commit()
        return receipt
    if draft.expires_at <= utc_now():
        raise HTTPException(410, '草稿已超时，请重新预订')

    travel_date = await boarding_date(db, draft)
    ensure_bookable_date(travel_date)
    try:
        quantity = validate_party(payload.passengers, travel_date)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error

    draft.seat_class = payload.seat_class or draft.seat_class
    stock = await available_segments(db, draft, quantity, lock=payload.pay_now)
    # 等待库存锁可能跨过草稿截止时间或中国标准时间的午夜。
    if draft.expires_at <= utc_now():
        raise HTTPException(410, '草稿已超时，请重新预订')
    ensure_bookable_date(travel_date)
    fare = sum(row.fare_fen for row in stock)
    fares = [passenger_fare(fare, passenger.ticket_type) for passenger in payload.passengers]
    order = Order(id=str(uuid4()), draft_id=draft.id, created_at=utc_now(),
                  **price_order(fares, quantity, payload.insurance))
    if payload.pay_now:
        complete_payment(order, stock, quantity)
    db.add(order)
    await db.flush()
    db.add_all([
        OrderPassenger(order_id=order.id, position=index, name=p.name, demo_id_tail=p.demo_id[-4:],
                       ticket_type=p.ticket_type, ticket_fen=amount)
        for index, (p, amount) in enumerate(zip(payload.passengers, fares), start=1)
    ])
    await db.flush()
    receipt = await order_info(db, order)
    await db.commit()
    return receipt


async def boarding_date(db: Db, draft: Draft) -> date:
    departure = await db.get(RunStop, (draft.run_id, draft.from_seq))
    if departure is None or departure.departure_at is None:
        raise HTTPException(404, '该乘车区间不存在')
    return departure.departure_at.date()


async def available_segments(db: Db, draft: Draft, quantity: int, *, lock: bool):
    statement = interval(draft.run_id, draft.from_seq, draft.to_seq, draft.seat_class)
    stock = (await db.scalars(statement.with_for_update() if lock else statement)).all()
    if len(stock) != draft.to_seq - draft.from_seq or any(row.remaining < quantity for row in stock):
        raise HTTPException(409, '该席别余票不足，支付未完成')
    return stock


def complete_payment(order: Order, stock, quantity: int):
    for row in stock:
        row.remaining -= quantity
    order.paid_at = utc_now().replace(microsecond=0)


@router.post('/pending-orders/{order_id}/pay')
async def pay_pending_order(order_id: UUID, db: Db, user: AuthUser):
    draft_id = await db.scalar(owned_orders(user).with_only_columns(Draft.id).where(Order.id == str(order_id)))
    if draft_id is None:
        raise HTTPException(404, '订单不存在')
    # 与直接提交使用同一把草稿行锁。拿锁后重新读订单，确保重复支付只扣一次。
    draft = await get_draft(db, UUID(draft_id), user, lock=True)
    order = await db.scalar(select(Order).where(Order.id == str(order_id), Order.draft_id == draft.id))
    if order is None:
        raise HTTPException(404, '订单不存在')
    if order.paid_at is None:
        travel_date = await boarding_date(db, draft)
        ensure_bookable_date(travel_date)
        quantity = await db.scalar(select(func.count()).select_from(OrderPassenger).where(
            OrderPassenger.order_id == order.id, OrderPassenger.ticket_type != 'free_child',
        ))
        stock = await available_segments(db, draft, quantity, lock=True)
        ensure_bookable_date(travel_date)
        complete_payment(order, stock, quantity)
    receipt = await order_info(db, order)
    await db.commit()
    return receipt
