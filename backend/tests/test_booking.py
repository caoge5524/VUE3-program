import asyncio
import math
import os
import time
from collections import Counter
from datetime import date, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.engine import make_url

from app.auth import passwords
from app.identity import ID_WEIGHTS
from app.main import create_app
from app.models import Draft, Inventory, Order, Run, RunStop, Schedule, Station, User
from app.rules import utc_now

LOGIN_PASSWORD = 'FixtureDemo123!'
PASSENGER = {'name': '测试乘客', 'demo_id': 'DEMO123456'}


def fixture_id_number(key, sequence):
    stem = f'{int(key, 16) % 1000000:06d}19900101{sequence:03d}'
    checksum = sum(int(digit) * weight for digit, weight in zip(stem, ID_WEIGHTS))
    return stem + '10X98765432'[checksum % 11]


async def seed(app, key):
    async with app.state.sessions.begin() as db:
        user = User(username=f'test_{key}', id_number=fixture_id_number(key, 1),
                    display_name='测试用户', password_hash=passwords.hash(LOGIN_PASSWORD))
        schedule = Schedule(code='T9001', category='测试', source_key=key, source_label='测试', service_days='ALL')
        stations = [Station(code=f'{key}{i}', name=f'测试站{i}', pinyin=f'test{i}', initials=f't{i}') for i in range(3)]
        stations[0].longitude, stations[0].latitude = 116.3, 39.8
        stations[2].longitude, stations[2].latitude = 114.3, 30.6
        db.add_all([user, schedule, *stations])
        await db.flush()
        run = Run(schedule_id=schedule.id, service_date=date(2030, 1, 1))
        db.add(run)
        await db.flush()
        db.add_all([
            RunStop(run_id=run.id, seq=1, station_id=stations[0].id, departure_at=datetime(2030, 1, 1, 23, 50)),
            RunStop(run_id=run.id, seq=2, station_id=stations[1].id, arrival_at=datetime(2030, 1, 2, 0, 20),
                    departure_at=datetime(2030, 1, 2, 0, 25)),
            RunStop(run_id=run.id, seq=3, station_id=stations[2].id, arrival_at=datetime(2030, 1, 2, 1, 0)),
            Inventory(run_id=run.id, seat_class='second', segment_seq=1, remaining=5, fare_fen=6000),
            Inventory(run_id=run.id, seat_class='second', segment_seq=2, remaining=5, fare_fen=5000),
            Inventory(run_id=run.id, seat_class='first', segment_seq=1, remaining=5, fare_fen=8500),
            Inventory(run_id=run.id, seat_class='first', segment_seq=2, remaining=1, fare_fen=7500),
        ])
        return user.id, schedule.id, run.id, [station.id for station in stations], user.username


async def remove_fixture(app, user, schedule, run, stations):
    async with app.state.sessions.begin() as db:
        drafts = select(Draft.id).where(Draft.run_id == run)
        await db.execute(delete(Order).where(Order.draft_id.in_(drafts)))
        await db.execute(delete(Draft).where(Draft.run_id == run))
        await db.execute(delete(Run).where(Run.id == run))
        await db.execute(delete(Schedule).where(Schedule.id == schedule))
        await db.execute(delete(Station).where(Station.id.in_(stations)))
        await db.execute(delete(User).where(User.id == user))


async def create_draft(client, run, seat='second', start=1, end=3):
    response = await client.post('/api/v1/booking-drafts', json={
        'run_id': run, 'seat_class': seat, 'from_seq': start, 'to_seq': end,
    })
    assert response.status_code == 201, response.text
    return response.json()['id']


async def submit(client, draft, passengers=None, *, pay_now=True):
    return await client.post(f'/api/v1/booking-drafts/{draft}/submit', json={
        'passengers': passengers or [PASSENGER], 'insurance': True, 'pay_now': pay_now,
    })


async def booking_checks(app, client, run, stations, monkeypatch):
    first_leg = await client.get('/api/v1/trains', params={
        'origin': stations[0], 'destination': stations[1], 'date': '2030-01-01',
    })
    assert first_leg.json()['items'][0]['duration_minutes'] == 30
    second_leg = await client.get('/api/v1/trains', params={
        'origin': stations[1], 'destination': stations[2], 'date': '2030-01-02',
        'available': 'true', 'seat_class': 'second', 'sort': 'duration',
    })
    assert second_leg.json()['items'][0]['departure_at'] == '2030-01-02T00:25:00+08:00'

    midnight_draft = await create_draft(client, run, end=2)
    with monkeypatch.context() as after_midnight:
        after_midnight.setattr('app.orders.railway_today', lambda: date(2030, 1, 2))
        past = await client.post('/api/v1/booking-drafts', json={
            'run_id': run, 'seat_class': 'second', 'from_seq': 1, 'to_seq': 2,
        })
        assert past.status_code == 409 and '乘车日期已过' in past.json()['detail']
        rejected = await submit(client, midnight_draft)
        assert rejected.status_code == 409 and '乘车日期已过' in rejected.json()['detail']
        await create_draft(client, run, start=2, end=3)
        async with app.state.sessions() as db:
            assert (await db.get(Inventory, (run, 'second', 1))).remaining == 5

    expired = await create_draft(client, run)
    async with app.state.sessions.begin() as db:
        await db.execute(update(Draft).where(Draft.id == expired).values(expires_at=utc_now() - timedelta(seconds=1)))
    assert (await submit(client, expired)).status_code == 410

    draft_ids = [await create_draft(client, run) for _ in range(30)]
    timings = []

    async def timed_submit(draft):
        start = time.perf_counter()
        response = await submit(client, draft)
        timings.append(time.perf_counter() - start)
        return response

    start = time.perf_counter()
    responses = await asyncio.gather(*(timed_submit(draft) for draft in draft_ids))
    elapsed = time.perf_counter() - start
    statuses = Counter(response.status_code for response in responses)
    assert statuses == {200: 5, 409: 25}, statuses
    assert all(response.json()['total_fen'] == 11300 for response in responses if response.status_code == 200)
    print(f'30 cross-segment HTTP submissions: {statuses}, {30 / elapsed:.1f} req/s, '
          f'P95 {sorted(timings)[math.ceil(.95 * len(timings)) - 1] * 1000:.1f} ms')

    async with app.state.sessions() as db:
        stock = (await db.scalars(select(Inventory.remaining).where(Inventory.run_id == run,
            Inventory.seat_class == 'second').order_by(Inventory.segment_seq))).all()
    assert stock == [0, 0]

    insufficient = await create_draft(client, run, 'first')
    assert (await submit(client, insufficient, [PASSENGER, {'name': '第二乘客', 'demo_id': 'DEMO123457'}])).status_code == 409
    async with app.state.sessions() as db:
        stock = (await db.scalars(select(Inventory.remaining).where(Inventory.run_id == run,
            Inventory.seat_class == 'first').order_by(Inventory.segment_seq))).all()
    assert stock == [5, 1]

    retries = await asyncio.gather(*(submit(client, insufficient) for _ in range(8)))
    assert all(response.status_code == 200 for response in retries)
    assert len({response.json()['id'] for response in retries}) == 1
    async with app.state.sessions() as db:
        stock = (await db.scalars(select(Inventory.remaining).where(Inventory.run_id == run,
            Inventory.seat_class == 'first').order_by(Inventory.segment_seq))).all()
    assert stock == [4, 0]
    loaded = await client.get(f'/api/v1/booking-drafts/{insufficient}')
    assert loaded.json()['order']['id'] == retries[0].json()['id']
    return retries[0].json()['id']


async def payment_checks(app, client, run, stations, monkeypatch):
    async with app.state.sessions.begin() as db:
        await db.execute(update(Inventory).where(
            Inventory.run_id == run, Inventory.seat_class == 'second',
        ).values(remaining=1))

    async def remaining(start, end, travel_date):
        results = await client.get('/api/v1/trains', params={
            'origin': stations[start], 'destination': stations[end], 'date': travel_date, 'seat_class': 'second',
        })
        return results.json()['items'][0]['seats'][0]['remaining']

    main_draft = await create_draft(client, run)
    competing_draft = await create_draft(client, run, start=2, end=3)
    deferred = await submit(client, main_draft, pay_now=False)
    competing = await submit(client, competing_draft, pay_now=False)
    assert deferred.status_code == competing.status_code == 200
    saved = deferred.json()
    assert saved['paid_at'] is None
    order_id = saved['id']
    assert (await submit(client, main_draft, pay_now=False)).json()['id'] == order_id
    assert (await client.get(f'/api/v1/orders/{order_id}')).status_code == 404
    assert (await client.get(f'/api/v1/orders/{order_id}/route')).status_code == 404
    assert (await client.get('/api/v1/pending-orders')).json()['total'] == 2
    assert await remaining(0, 1, '2030-01-01') == await remaining(1, 2, '2030-01-02') == 1

    path = f'/api/v1/pending-orders/{order_id}/pay'
    with monkeypatch.context() as after_departure:
        after_departure.setattr('app.orders.railway_today', lambda: date(2030, 1, 2))
        assert (await client.post(path)).status_code == 409
    payments = await asyncio.gather(*(client.post(path) for _ in range(4)))
    assert all(response.status_code == 200 and response.json()['paid_at'] for response in payments)
    assert len({response.json()['paid_at'] for response in payments}) == 1
    assert await remaining(0, 1, '2030-01-01') == await remaining(1, 2, '2030-01-02') == 0
    assert (await client.get(f'/api/v1/orders/{order_id}')).json()['total_fen'] == saved['total_fen']
    competing_id = competing.json()['id']
    assert (await client.post(f'/api/v1/pending-orders/{competing_id}/pay')).status_code == 409
    pending = (await client.get('/api/v1/pending-orders')).json()
    assert pending['total'] == 1 and pending['items'][0]['id'] == competing_id


def test_mysql_booking(monkeypatch):
    url = os.getenv('TEST_DATABASE_URL')
    if not url:
        pytest.skip('Set TEST_DATABASE_URL to a migrated MySQL test database')
    database = make_url(url).database or ''
    if not database.endswith('_test'):
        pytest.fail('The integration test requires an isolated database ending in _test')
    monkeypatch.setenv('DATABASE_URL', url)
    monkeypatch.setenv('SESSION_COOKIE_SECURE', 'false')
    monkeypatch.setattr('app.orders.railway_today', lambda: date(2030, 1, 1))

    async def check():
        app = create_app()
        async with app.router.lifespan_context(app):
            key = uuid4().hex[:9]
            user, schedule, run, stations, username = await seed(app, key)
            try:
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url='http://test') as client:
                    assert (await client.get('/api/v1/stations')).status_code == 401
                    assert (await client.get('/api/v1/orders')).status_code == 401
                    assert (await client.get('/api/v1/rail-map')).status_code == 401
                    assert (await client.patch('/api/v1/profile', json={'display_name': '新名称'})).status_code == 401
                    login = await client.post('/api/v1/auth/login', json={
                        'id_number': fixture_id_number(key, 1).lower(), 'password': LOGIN_PASSWORD,
                    })
                    assert login.status_code == 200
                    assert 'HttpOnly' in login.headers['set-cookie']
                    assert (await client.get('/api/v1/auth/me')).json()['username'] == username
                    assert (await client.get('/api/v1/orders')).json() == {'items': [], 'total': 0, 'page_size': 12}
                    assert (await client.patch('/api/v1/profile', json={'display_name': '   '})).status_code == 422
                    updated = await client.patch('/api/v1/profile', json={'display_name': '  新显示名称  '})
                    assert updated.json()['username'] == username
                    assert updated.json()['display_name'] == '新显示名称'
                    assert '*' in updated.json()['id_number_masked']
                    assert (await client.get('/api/v1/auth/me')).json() == updated.json()
                    order_id = await booking_checks(app, client, run, stations, monkeypatch)

                    orders = (await client.get('/api/v1/orders')).json()
                    assert orders['total'] == len(orders['items']) == 6
                    summary = next(item for item in orders['items'] if item['id'] == order_id)
                    assert summary['seat_class'] == 'first' and summary['trip']['destination'] == '测试站2'
                    assert (await client.get('/api/v1/orders?page=2')).json()['items'] == []
                    assert (await client.get('/api/v1/orders?page=0')).status_code == 422
                    detail = (await client.get(f'/api/v1/orders/{order_id}')).json()
                    assert detail['total_fen'] == summary['total_fen']
                    assert detail['trip'] == summary['trip']
                    assert detail['passengers'] == [
                        {'name': '测试乘客', 'demo_id_tail': '3456', 'ticket_type': 'adult', 'ticket_fen': 16000},
                    ]
                    network = (await client.get('/api/v1/rail-map')).json()
                    assert {row['id'] for row in network['stations']} & set(stations) == {stations[0], stations[2]}
                    outline = (await client.get(f'/api/v1/orders/{order_id}/route')).json()
                    assert [stop['seq'] for stop in outline['stops']] == [1, 2, 3]
                    assert [stop['code'] for stop in outline['stops']] == [f'{key}{i}' for i in range(3)]
                    assert [stop['coordinates'] is not None for stop in outline['stops']] == [True, False, True]
                    assert outline['stops'][1]['arrival_at'] == '2030-01-02T00:20:00+08:00'

                    mixed_id = await create_draft(client, run, 'first', end=2)
                    adult = {**PASSENGER, 'birth_date': '2000-01-01'}
                    free = {'name': '免票儿童', 'demo_id': 'DEMO100001', 'ticket_type': 'free_child', 'birth_date': '2024-01-02'}
                    student = {'name': '学生旅客', 'demo_id': 'DEMO100002', 'ticket_type': 'student'}
                    military = {'name': '优待旅客', 'demo_id': 'DEMO100003', 'ticket_type': 'military', 'entitlement_confirmed': True}
                    child = {'name': '儿童旅客', 'demo_id': 'DEMO100004', 'ticket_type': 'child', 'birth_date': '2024-01-01'}
                    assert (await submit(client, mixed_id, [free])).status_code == 422
                    assert (await submit(client, mixed_id, [adult, free, {**free, 'demo_id': 'DEMO100005'}])).status_code == 422
                    assert (await submit(client, mixed_id, [adult, {**free, 'birth_date': '2024-01-01'}])).status_code == 422
                    assert (await submit(client, mixed_id, [adult, student])).status_code == 422
                    assert (await submit(client, mixed_id, [adult, {**child, 'birth_date': '2016-01-01'}])).status_code == 422
                    mixed = await submit(client, mixed_id, [adult, free, {**student, 'entitlement_confirmed': True}, military, child])
                    assert mixed.status_code == 200, mixed.text
                    assert [p['ticket_fen'] for p in mixed.json()['passengers']] == [8500, 0, 6375, 4250, 4250]
                    assert mixed.json()['discount_fen'] == 0
                    assert mixed.json()['total_fen'] == 24575
                    async with app.state.sessions() as db:
                        row = await db.get(Inventory, (run, 'first', 1))
                        assert row.remaining == 0

                    number = next(number for sequence in range(2, 20)
                                  if (number := fixture_id_number(key, sequence)).endswith('X'))
                    try:
                        async with httpx.AsyncClient(transport=transport, base_url='http://test') as other:
                            payload = {'id_number': number.lower(), 'password': LOGIN_PASSWORD, 'display_name': '另一用户'}
                            invalid = await other.post('/api/v1/auth/register', json={**payload, 'password': 'short'})
                            assert invalid.status_code == 422 and '"short"' not in invalid.text and number.lower() not in invalid.text
                            registrations = await asyncio.gather(
                                other.post('/api/v1/auth/register', json=payload),
                                other.post('/api/v1/auth/register', json={**payload, 'id_number': number}),
                            )
                            assert sorted(response.status_code for response in registrations) == [201, 409]
                            assert all(number not in response.text for response in registrations)
                            async with app.state.sessions() as db:
                                registered = await db.scalar(select(User).where(User.id_number == number))
                                assert registered.password_hash != LOGIN_PASSWORD
                            login = await other.post('/api/v1/auth/login', json={'id_number': number, 'password': LOGIN_PASSWORD})
                            assert login.status_code == 200
                            assert (await other.get('/api/v1/orders')).json()['items'] == []
                            assert (await other.get(f'/api/v1/orders/{order_id}')).status_code == 404
                            assert (await other.get(f'/api/v1/orders/{order_id}/route')).status_code == 404
                            assert (await other.get('/api/v1/auth/me')).json()['display_name'] == '另一用户'
                    finally:
                        async with app.state.sessions.begin() as db:
                            await db.execute(delete(User).where(User.id_number == number))

                    await payment_checks(app, client, run, stations, monkeypatch)
                    assert (await client.post('/api/v1/auth/logout')).status_code == 204
                    assert (await client.get('/api/v1/auth/me')).status_code == 401
            finally:
                await remove_fixture(app, user, schedule, run, stations)

    asyncio.run(check())
