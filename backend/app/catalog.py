"""车站联想、按上车日期查询直达班次，以及经停时刻读取。"""

from datetime import date, datetime, time, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import and_, func, literal, literal_column, or_, select, union_all
from sqlalchemy.orm import aliased

from .auth import AuthUser, Db
from .cities import CATALOG, CITY_CODES, STATION_CITY
from .models import Inventory, Run, RunStop, Schedule, ScheduleStop, Station
from .rules import SEATS, railway_iso
from .schemas import SeatClass

router = APIRouter(tags=['timetable'])


def station_location(station: Station) -> list[float] | None:
    longitude, latitude = station.longitude, station.latitude
    if longitude is None or latitude is None or not (-180 <= longitude <= 180 and -85 <= latitude <= 85):
        return None
    if longitude == latitude == 0:
        return None
    return [longitude, latitude]


@router.get('/rail-map')
async def rail_map(db: Db, user: AuthUser):
    rows = (await db.scalars(select(Station).where(Station.longitude.is_not(None), Station.latitude.is_not(None)))).all()
    points = {station.id: location for station in rows if (location := station_location(station)) is not None}
    next_stop = aliased(ScheduleStop)
    pairs = (await db.execute(
        select(func.least(ScheduleStop.station_id, next_stop.station_id),
               func.greatest(ScheduleStop.station_id, next_stop.station_id))
        .join(next_stop, (next_stop.schedule_id == ScheduleStop.schedule_id) & (next_stop.seq == ScheduleStop.seq + 1))
        .where(ScheduleStop.station_id != next_stop.station_id).distinct()
    )).all()
    return {
        'stations': [{'id': station.id, 'name': station.name, 'code': station.code, 'city': STATION_CITY.get(station.code),
                      'pinyin': station.pinyin, 'initials': station.initials, 'coordinates': points[station.id]}
                     for station in rows if station.id in points],
        'links': [[left, right] for left, right in pairs if left in points and right in points],
    }


@router.get('/rail-cities')
async def rail_cities(db: Db, user: AuthUser):
    rows = (await db.execute(select(Station.id, Station.code, Station.name, Station.pinyin, Station.initials))).all()
    present = {row.code for row in rows}
    return {
        'cities': [{'name': name, 'pinyin': pinyin, 'initials': initials}
                   for name, pinyin, initials, codes, _ in CATALOG if present.intersection(codes)],
        'stations': [{'id': row.id, 'code': row.code, 'name': row.name, 'pinyin': row.pinyin,
                      'initials': row.initials, 'city': STATION_CITY.get(row.code)} for row in rows],
    }


@router.get('/stations')
async def stations(db: Db, user: AuthUser, keyword: Annotated[str, Query(max_length=80)] = ''):
    term = keyword.strip().lower()
    statement = select(Station)
    if term:
        statement = statement.where(or_(
            Station.name.startswith(term, autoescape=True), Station.pinyin.startswith(term, autoescape=True),
            Station.initials.startswith(term, autoescape=True), Station.code.startswith(term.upper(), autoescape=True),
        )).order_by((Station.name == term).desc())
    found = (await db.scalars(statement.order_by(Station.name, Station.id).limit(20))).all()
    return [{'id': row.id, 'code': row.code, 'name': row.name} for row in found]


def seat_offer(seat_class: str, remaining: int, fare_fen: int) -> dict:
    return {'seat_class': seat_class, 'label': SEATS[seat_class], 'remaining': remaining, 'fare_fen': int(fare_fen)}


@router.get('/trains')
async def trains(
    db: Db, user: AuthUser, date: date,
    origin: Annotated[int, Query(gt=0)] | None = None,
    destination: Annotated[int, Query(gt=0)] | None = None,
    origin_city: Annotated[str, Query(min_length=1, max_length=80)] | None = None,
    destination_city: Annotated[str, Query(min_length=1, max_length=80)] | None = None,
    category: Annotated[str, Query(pattern=r'^[A-Z]$')] | None = None,
    seat_class: SeatClass | None = None, available: bool = False,
    sort: Literal['departure', 'duration'] = 'departure',
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=40)] = 12,
):
    if (origin is None) == (origin_city is None) or (destination is None) == (destination_city is None):
        raise HTTPException(422, '出发地和到达地须分别选择一个城市或车站')
    if (origin is not None and origin == destination) or (origin_city and origin_city == destination_city):
        raise HTTPException(422, '出发地与到达地不能相同')
    if any(city and city not in CITY_CODES for city in (origin_city, destination_city)):
        raise HTTPException(422, '请选择铁路城市目录中的城市')

    departure, arrival = aliased(RunStop), aliased(RunStop)
    from_station, to_station = aliased(Station), aliased(Station)
    endpoints = (
        departure.station_id == origin if origin_city is None else from_station.code.in_(CITY_CODES[origin_city]),
        arrival.station_id == destination if destination_city is None else to_station.code.in_(CITY_CODES[destination_city]),
    )
    # 按所选经停站的实际出发日期查票，中途次日上车的班次也能命中。
    day_start = datetime.combine(date, time.min)
    duration = func.timestampdiff(literal_column('MINUTE'), departure.departure_at, arrival.arrival_at)
    matches = (
        select(
            Run.id.label('run_id'), Schedule.code, Schedule.category, Schedule.source_label,
            departure.seq.label('from_seq'), arrival.seq.label('to_seq'), departure.departure_at,
            arrival.arrival_at, from_station.name.label('origin'), to_station.name.label('destination'),
            duration.label('duration_minutes'),
        )
        .select_from(departure)
        .join(arrival, and_(arrival.run_id == departure.run_id, arrival.seq > departure.seq))
        .join(Run, Run.id == departure.run_id)
        .join(Schedule, Schedule.id == Run.schedule_id)
        .join(from_station, from_station.id == departure.station_id)
        .join(to_station, to_station.id == arrival.station_id)
        .where(
            *endpoints,
            departure.departure_at >= day_start, departure.departure_at < day_start + timedelta(days=1),
            arrival.arrival_at.is_not(None),
        )
    )
    if category:
        matches = matches.where(Schedule.code.startswith(category, autoescape=True))
    if seat_class or available:
        stock = select(Inventory.seat_class).where(
            Inventory.run_id == departure.run_id,
            Inventory.segment_seq >= departure.seq, Inventory.segment_seq < arrival.seq,
        ).group_by(Inventory.seat_class).having(func.count() == arrival.seq - departure.seq)
        if seat_class:
            stock = stock.where(Inventory.seat_class == seat_class)
        if available:
            stock = stock.having(func.min(Inventory.remaining) > 0)
        matches = matches.where(stock.correlate(departure, arrival).exists())

    total = int(await db.scalar(select(func.count()).select_from(matches.subquery())) or 0)
    order = [duration] if sort == 'duration' else []
    rows = (await db.execute(matches.order_by(*order, departure.departure_at, Run.id, departure.seq, arrival.seq)
                             .offset((page - 1) * page_size).limit(page_size))).mappings().all()
    if not rows:
        return {'total': total, 'items': []}

    # 只对当前页区间批量汇总库存和价格，避免逐条结果查询。
    interval_queries = [
        select(literal(row.run_id).label('run_id'), literal(row.from_seq).label('from_seq'),
               literal(row.to_seq).label('to_seq')) for row in rows
    ]
    intervals = (union_all(*interval_queries) if len(rows) > 1 else interval_queries[0]).subquery()
    stock = select(
        intervals.c.run_id, intervals.c.from_seq, intervals.c.to_seq, Inventory.seat_class,
        func.min(Inventory.remaining), func.sum(Inventory.fare_fen),
    ).join(Inventory, and_(Inventory.run_id == intervals.c.run_id,
                          Inventory.segment_seq >= intervals.c.from_seq,
                          Inventory.segment_seq < intervals.c.to_seq)).group_by(
        intervals.c.run_id, intervals.c.from_seq, intervals.c.to_seq, Inventory.seat_class,
    ).having(func.count() == intervals.c.to_seq - intervals.c.from_seq)
    if seat_class:
        stock = stock.where(Inventory.seat_class == seat_class)
    offers = {}
    for run_id, start, end, kind, remaining, fare in (await db.execute(stock)).all():
        offers.setdefault((run_id, start, end), {})[kind] = seat_offer(kind, remaining, fare)

    items = []
    for row in rows:
        item = dict(row)
        item['departure_at'] = railway_iso(row.departure_at)
        item['arrival_at'] = railway_iso(row.arrival_at)
        classes = offers.get((row.run_id, row.from_seq, row.to_seq), {})
        item['seats'] = [classes[kind] for kind in SEATS if kind in classes]
        items.append(item)
    return {'total': total, 'items': items}


@router.get('/runs/{run_id}/stops')
async def run_stops(run_id: int, db: Db, user: AuthUser):
    details = (await db.execute(select(Run, Schedule).join(Schedule, Schedule.id == Run.schedule_id)
                                .where(Run.id == run_id))).one_or_none()
    if not details:
        raise HTTPException(404, '该班次不存在')
    run, schedule = details
    rows = (await db.execute(select(RunStop, Station).join(Station, Station.id == RunStop.station_id)
                             .where(RunStop.run_id == run.id).order_by(RunStop.seq))).all()
    return {
        'code': schedule.code, 'source_label': schedule.source_label,
        'stops': [{
            'seq': stop.seq, 'station': station.name, 'station_code': station.code,
            'scheduled_arrival_at': railway_iso(stop.arrival_at),
            'scheduled_departure_at': railway_iso(stop.departure_at),
            'estimated_arrival_at': railway_iso(stop.estimated_arrival_at),
        } for stop, station in rows],
    }
