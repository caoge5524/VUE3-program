"""创建和读取订单草稿，提交时原子扣减区段库存并保存订单。"""

from datetime import timedelta
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from .auth import AuthUser, Db
from .catalog import seat_offer
from .models import Draft, Inventory, Order, OrderPassenger, Run, RunStop, Schedule, Station
from .rules import price_order, pricing_policy, railway_iso, utc_iso, utc_now
from .schemas import DraftInput, SubmitInput

router = APIRouter(tags=['booking'])
DRAFT_LIFETIME = timedelta(minutes=15)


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
    return {
        'run_id': run_id, 'code': schedule.code, 'source_label': schedule.source_label,
        'origin': origin.name, 'origin_id': origin.id,
        'destination': destination.name, 'destination_id': destination.id,
        'departure_at': railway_iso(departure.departure_at), 'arrival_at': railway_iso(arrival.arrival_at),
    }


async def order_info(db: Db, order: Order) -> dict:
    passengers = (await db.scalars(select(OrderPassenger).where(OrderPassenger.order_id == order.id)
                                   .order_by(OrderPassenger.position))).all()
    return {
        'id': order.id, 'created_at': utc_iso(order.created_at),
        'ticket_fen': order.ticket_fen, 'insurance_fen': order.insurance_fen,
        'discount_fen': order.discount_fen, 'total_fen': order.total_fen,
        'passengers': [{'name': passenger.name, 'demo_id_tail': passenger.demo_id_tail} for passenger in passengers],
    }


@router.post('/booking-drafts', status_code=201)
async def create_draft(payload: DraftInput, db: Db, user: AuthUser):
    await trip_info(db, payload.run_id, payload.from_seq, payload.to_seq)
    stock = (await db.scalars(interval(payload.run_id, payload.from_seq, payload.to_seq, payload.seat_class))).all()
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

    seat_class = payload.seat_class or draft.seat_class
    stock = (await db.scalars(interval(draft.run_id, draft.from_seq, draft.to_seq, seat_class)
                              .with_for_update())).all()
    # 获取库存锁可能等待，需要按获得锁后的时间再检查草稿有效期。
    if draft.expires_at <= utc_now():
        raise HTTPException(410, '草稿已超时，请重新预订')
    quantity = len(payload.passengers)
    if len(stock) != draft.to_seq - draft.from_seq or any(row.remaining < quantity for row in stock):
        raise HTTPException(409, '该席别余票不足，请刷新后重选')

    # 各段库存检查通过后才开始修改，订单、乘客和库存共用一次提交。
    for row in stock:
        row.remaining -= quantity
    draft.seat_class = seat_class
    fare = sum(row.fare_fen for row in stock)
    order = Order(id=str(uuid4()), draft_id=draft.id, created_at=utc_now(),
                  **price_order(fare, quantity, payload.insurance))
    db.add(order)
    await db.flush()
    db.add_all([
        OrderPassenger(order_id=order.id, position=index, name=p.name, demo_id_tail=p.demo_id[-4:])
        for index, p in enumerate(payload.passengers, start=1)
    ])
    await db.flush()
    receipt = await order_info(db, order)
    await db.commit()
    return receipt
