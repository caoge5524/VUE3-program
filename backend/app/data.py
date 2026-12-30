"""下载固定数据源、替换时刻数据和补充近期演示班次的命令行入口。"""

import argparse
import asyncio
import hashlib
import json
import subprocess
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

from sqlalchemy import delete, select
from sqlalchemy.engine import make_url

from . import compass
from .auth import passwords
from .db import BACKEND_ROOT, database_url, make_engine, make_sessions
from .identity import DEMO_ID_NUMBER, DEMO_USERNAME
from .importer import SOURCE_BLOB, SOURCE_LABEL, SOURCE_SHA256, import_source, insert_batches, store_templates, write_report
from .models import Draft, Inventory, LoginSession, Order, OrderPassenger, Run, RunStop, Schedule, ScheduleStop, Station, User
from .rules import railway_today

DEFAULT_WORKBOOK = BACKEND_ROOT / 'data' / 'parse12306-20160310.xlsx'
DEFAULT_REPORT = BACKEND_ROOT / 'data' / 'import-report.json'
DEFAULT_SNAPSHOT_DIR = BACKEND_ROOT / 'data'
DEMO_PASSWORD = 'RailDemo2026!'


def fetch_source(destination: Path):
    fetch_asset(destination, SOURCE_BLOB, SOURCE_SHA256, headers=['-H', 'Accept: application/vnd.github.raw+json'])


def fetch_asset(destination: Path, url: str, digest: str | None, headers=()):
    if destination.is_file() and (digest is None or hashlib.sha256(destination.read_bytes()).hexdigest() == digest):
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix('.download')
    try:
        subprocess.run([
            'curl', '--fail', '--silent', '--show-error', '--location', '--retry', '2', '--max-time', '120',
            *headers, url, '--output', str(temporary),
        ], check=True)
        if digest and hashlib.sha256(temporary.read_bytes()).hexdigest() != digest:
            raise ValueError(f'{destination.name} 与固定版本的 SHA-256 不一致')
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def absolute_time(origin: datetime, minute: int | None) -> datetime | None:
    return origin + timedelta(minutes=minute) if minute is not None else None


def compass_operates(service: dict, day: date) -> bool:
    observed = service['dates'].get(day.isoformat())
    if observed is not None:
        return observed
    return service['weekdays'] is None or day.isoweekday() in service['weekdays']


async def demo_schedules(db):
    modern = (await db.scalars(select(Schedule).where(
        Schedule.source_label == compass.SOURCE_LABEL, Schedule.category.in_(['G', 'D', 'C']),
    ).order_by(Schedule.id))).all()
    if modern:
        return {item.id: json.loads(item.service_days) for item in modern}
    legacy = (await db.scalars(
        select(Schedule).where(Schedule.source_label == SOURCE_LABEL, Schedule.service_days == 'ALL')
        .order_by(Schedule.code, Schedule.internal_number, Schedule.source_key)
    )).all()
    first_variant = {}
    for schedule in legacy:
        first_variant.setdefault(schedule.code, schedule.id)
    return dict.fromkeys(first_variant.values())


async def seed_demo(db, start: date, days: int):
    schedules = await demo_schedules(db)
    if not schedules:
        raise ValueError('请先导入列车时刻表')

    if not await db.scalar(select(User.id).where(User.username == DEMO_USERNAME)):
        db.add(User(username=DEMO_USERNAME, id_number=DEMO_ID_NUMBER,
                    display_name='铁路体验用户', password_hash=passwords.hash(DEMO_PASSWORD)))
    # 同时生成上一天的开行班次，以覆盖当前首日从次日经停站上车的查询。
    first_day = start - timedelta(days=1)
    end_day = start + timedelta(days=days - 1)
    all_stops = defaultdict(list)
    for stop in (await db.scalars(select(ScheduleStop).where(ScheduleStop.schedule_id.in_(schedules))
                                 .order_by(ScheduleStop.schedule_id, ScheduleStop.seq))).all():
        all_stops[stop.schedule_id].append(stop)
    inserted = 0
    for offset in range(days + 1):
        service_date = first_day + timedelta(days=offset)
        prior = set(await db.scalars(select(Run.schedule_id).where(Run.service_date == service_date)))
        pending = {key for key, service in schedules.items()
                   if key not in prior and (service is None or compass_operates(service, service_date))}
        if pending:
            await seed_day(db, service_date, pending, all_stops)
            inserted += len(pending)
    return {'new_runs': inserted, 'selectable_start': start.isoformat(), 'selectable_end': end_day.isoformat()}


async def seed_day(db, service_date, pending, all_stops):
    await insert_batches(db, Run, [{'schedule_id': key, 'service_date': service_date} for key in sorted(pending)])
    stop_rows, stock_rows = [], []
    origin = datetime.combine(service_date, time.min)
    for run_id, schedule_id in (await db.execute(
        select(Run.id, Run.schedule_id).where(Run.service_date == service_date, Run.schedule_id.in_(pending))
    )).all():
        stops = all_stops[schedule_id]
        for stop in stops:
            stop_rows.append({
                'run_id': run_id, 'seq': stop.seq, 'station_id': stop.station_id,
                'arrival_at': absolute_time(origin, stop.arrival_minute),
                'departure_at': absolute_time(origin, stop.departure_minute),
            })
        for left, right in zip(stops, stops[1:]):
            minutes = max(1, right.arrival_minute - left.departure_minute)
            basic = 900 + minutes * 42
            stock_rows.extend([
                {'run_id': run_id, 'segment_seq': left.seq, 'seat_class': 'second',
                 'remaining': 18, 'fare_fen': basic},
                {'run_id': run_id, 'segment_seq': left.seq, 'seat_class': 'first',
                 'remaining': 5, 'fare_fen': basic * 155 // 100},
            ])
    await insert_batches(db, RunStop, stop_rows)
    await insert_batches(db, Inventory, stock_rows)


def confirm_replace_database(expected: str):
    target = make_url(database_url())
    if (target.host not in ('127.0.0.1', 'localhost', '::1') or target.database != expected
            or expected not in ('railway_12306_dev', 'railway_12306_refresh_test')):
        raise ValueError('仅可替换本机指定的 railway_12306_dev 或 railway_12306_refresh_test')


async def replace_compass(db, prepared, start: date, days: int):
    stations, variants, report = prepared
    deleted = {}
    for table in (OrderPassenger, Order, Draft, LoginSession, Inventory, RunStop, Run, ScheduleStop, Schedule, Station, User):
        result = await db.execute(delete(table))
        deleted[table.__tablename__] = result.rowcount
    report.update(await store_templates(db, stations, variants, compass.SOURCE_LABEL))
    report.update(await seed_demo(db, start, days))
    if not report['new_runs']:
        raise ValueError('新数据没有生成可查询的近期班次')
    report['removed_rows'] = deleted
    return report


async def replace_and_report(db, args, prepared):
    destination = args.report.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent, prefix='rail-import-', suffix='.tmp', delete=False) as stream:
        temporary = Path(stream.name)
    try:
        async with db.begin():
            report = await replace_compass(db, prepared, args.start or railway_today(), args.days)
            write_report(temporary, report)
        temporary.replace(destination)
        return report
    finally:
        temporary.unlink(missing_ok=True)


async def main(args):
    if args.command == 'fetch':
        fetch_source(args.workbook)
        print(args.workbook)
        return

    if args.command == 'fetch-compass':
        for name, url, digest in (compass.SNAPSHOT, compass.COORDINATES, compass.STATION_NAMES):
            try:
                fetch_asset(args.directory / name, url, digest)
            except subprocess.CalledProcessError:
                if digest:
                    raise
                print('车站拼音表下载失败，仍可用站名或电报码查票')
        return

    if args.command == 'replace-compass':
        confirm_replace_database(args.database)
        prepared = compass.read_compass(args.directory)

    engine = make_engine()
    try:
        async with make_sessions(engine)() as db:
            if args.command == 'import':
                report = await import_source(db, args.workbook, args.report)
            elif args.command == 'replace-compass':
                report = await replace_and_report(db, args, prepared)
            else:
                report = await seed_demo(db, args.start or railway_today(), args.days)
                await db.commit()
            if 'warnings' in report:
                report['warning_count'] = len(report.pop('warnings'))
            print(json.dumps(report, ensure_ascii=False))
    finally:
        await engine.dispose()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='管理铁路实训演示数据')
    commands = parser.add_subparsers(dest='command', required=True)
    fetch = commands.add_parser('fetch')
    fetch.add_argument('--workbook', type=Path, default=DEFAULT_WORKBOOK)
    source = commands.add_parser('import')
    source.add_argument('--workbook', type=Path, default=DEFAULT_WORKBOOK)
    source.add_argument('--report', type=Path, default=DEFAULT_REPORT)
    demo = commands.add_parser('seed-demo')
    demo.add_argument('--start', type=date.fromisoformat)
    demo.add_argument('--days', type=int, choices=range(1, 15), default=7, metavar='1..14')
    compass_fetch = commands.add_parser('fetch-compass')
    compass_fetch.add_argument('--directory', type=Path, default=DEFAULT_SNAPSHOT_DIR)
    compass_replace = commands.add_parser('replace-compass', help='清空指定本机库，再导入车次罗盘快照')
    compass_replace.add_argument('--database', required=True, help='要清空的数据库名称，必须与 DATABASE_URL 一致')
    compass_replace.add_argument('--directory', type=Path, default=DEFAULT_SNAPSHOT_DIR)
    compass_replace.add_argument('--report', type=Path, default=DEFAULT_SNAPSHOT_DIR / 'train-compass-report.json')
    compass_replace.add_argument('--start', type=date.fromisoformat)
    compass_replace.add_argument('--days', type=int, choices=range(1, 15), default=7, metavar='1..14')
    asyncio.run(main(parser.parse_args()))
