"""下载固定数据源、导入历史数据和补充近期模拟班次的命令行入口。"""

import argparse
import asyncio
import hashlib
import json
import subprocess
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path

from sqlalchemy import select

from .auth import passwords
from .db import BACKEND_ROOT, make_engine, make_sessions
from .importer import SOURCE_BLOB, SOURCE_LABEL, SOURCE_SHA256, import_source, insert_batches
from .models import Inventory, Run, RunStop, Schedule, ScheduleStop, User
from .rules import railway_today

DEFAULT_WORKBOOK = BACKEND_ROOT / 'data' / 'parse12306-20160310.xlsx'
DEFAULT_REPORT = BACKEND_ROOT / 'data' / 'import-report.json'
DEMO_USERNAME = 'rail_demo'
DEMO_PASSWORD = 'RailDemo2026!'


def fetch_source(destination: Path):
    if destination.is_file() and hashlib.sha256(destination.read_bytes()).hexdigest() == SOURCE_SHA256:
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix('.download')
    try:
        subprocess.run([
            'curl', '--fail', '--silent', '--show-error', '--location', '--retry', '2', '--max-time', '120',
            '-H', 'Accept: application/vnd.github.raw+json', SOURCE_BLOB, '--output', str(temporary),
        ], check=True)
        if hashlib.sha256(temporary.read_bytes()).hexdigest() != SOURCE_SHA256:
            raise ValueError('下载的工作簿与固定版本的 SHA-256 不一致')
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def absolute_time(origin: datetime, minute: int | None) -> datetime | None:
    return origin + timedelta(minutes=minute) if minute is not None else None


async def seed_demo(db, start: date, days: int):
    schedules = (await db.scalars(
        select(Schedule).where(Schedule.source_label == SOURCE_LABEL, Schedule.service_days == 'ALL')
        .order_by(Schedule.code, Schedule.internal_number, Schedule.source_key)
    )).all()
    first_variant = {}
    for schedule in schedules:
        first_variant.setdefault(schedule.code, schedule.id)
    if not first_variant:
        raise ValueError('请先导入 Parse12306 历史时刻表')

    if not await db.scalar(select(User.id).where(User.username == DEMO_USERNAME)):
        db.add(User(username=DEMO_USERNAME, display_name='铁路体验用户', password_hash=passwords.hash(DEMO_PASSWORD)))
    # 同时生成上一天的开行班次，以覆盖当前首日从次日经停站上车的查询。
    first_day = start - timedelta(days=1)
    end_day = start + timedelta(days=days - 1)
    schedule_ids = list(first_variant.values())
    date_filter = Run.service_date.between(first_day, end_day)
    prior = set((await db.execute(select(Run.schedule_id, Run.service_date).where(date_filter))).all())
    pending = {(schedule_id, first_day + timedelta(days=offset))
               for schedule_id in schedule_ids for offset in range(days + 1)} - prior
    await insert_batches(db, Run, [{'schedule_id': key, 'service_date': service_date}
                                   for key, service_date in sorted(pending)])
    all_stops = defaultdict(list)
    for stop in (await db.scalars(select(ScheduleStop).where(ScheduleStop.schedule_id.in_(schedule_ids))
                                 .order_by(ScheduleStop.schedule_id, ScheduleStop.seq))).all():
        all_stops[stop.schedule_id].append(stop)
    stop_rows, stock_rows = [], []
    for run_id, schedule_id, service_date in (await db.execute(
        select(Run.id, Run.schedule_id, Run.service_date).where(date_filter)
    )).all():
        if (schedule_id, service_date) not in pending:
            continue
        origin = datetime.combine(service_date, time.min)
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
    await db.commit()
    return {'new_runs': len(pending), 'selectable_start': start.isoformat(), 'selectable_end': end_day.isoformat()}


async def main(args):
    if args.command == 'fetch':
        fetch_source(args.workbook)
        print(args.workbook)
        return

    engine = make_engine()
    try:
        async with make_sessions(engine)() as db:
            if args.command == 'import':
                report = await import_source(db, args.workbook, args.report)
                report['warning_count'] = len(report.pop('warnings'))
            else:
                report = await seed_demo(db, args.start or railway_today(), args.days)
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
    asyncio.run(main(parser.parse_args()))
