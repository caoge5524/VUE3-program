"""校验并解析固定版 Parse12306 工作簿，写入可追溯的时刻模板。"""

import hashlib
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import time
from pathlib import Path

from openpyxl import load_workbook
from sqlalchemy import insert, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Schedule, ScheduleStop, Station

SOURCE_LABEL = 'Parse12306 · 2016-03-10'
SOURCE_SHA256 = 'ee931e4296a33a8f1154dbccac9e0e427f216db5559e547dcad2fe3d60903364'
SOURCE_BLOB = 'https://api.github.com/repos/metromancn/Parse12306/git/blobs/f8ea96d2319ac3e7a4a6836eb7269de9beddcf3c'


@dataclass(frozen=True)
class Stop:
    seq: int
    station_code: str
    arrival_minute: int | None
    departure_minute: int | None


@dataclass(frozen=True)
class Variant:
    source_key: str
    code: str
    category: str
    internal_number: str | None
    service_days: str
    stops: tuple[Stop, ...]


def clock_minute(value) -> int | None:
    if value in (None, '', '----', '--', '-'):
        return None
    if isinstance(value, time):
        return value.hour * 60 + value.minute
    if isinstance(value, (float, int)) and 0 <= value < 1:
        return round(value * 1440) % 1440
    if isinstance(value, str):
        pieces = re.fullmatch(r'(\d{1,2})[:：](\d{2})(?::\d{2})?', value.strip())
        if pieces and 0 <= int(pieces[1]) < 24 and 0 <= int(pieces[2]) < 60:
            return int(pieces[1]) * 60 + int(pieces[2])
    raise ValueError(f'无法解析时刻 {value!r}')


def add_day_offset(minute: int | None, previous: int) -> tuple[int | None, int]:
    """同一班次的时刻回绕时推进到下一自然日。"""
    if minute is None:
        return None, previous
    absolute = previous // 1440 * 1440 + minute
    if absolute < previous:
        absolute += 1440
    return absolute, absolute


def station_rows(sheet, warnings: list[str]) -> tuple[dict, dict]:
    stations, code_by_name = {}, defaultdict(set)
    for line, row in enumerate(sheet.iter_rows(min_row=2, max_col=8, values_only=True), 2):
        if not any(value is not None for value in row):
            continue
        _, name, code, pinyin, initials, _, longitude, latitude = row
        # 此版本工作簿的 B 列为站名、C 列为电报码，实际数据与表头顺序相反。
        if not name or not re.fullmatch(r'[A-Z]{3}', str(code or '').strip()):
            warnings.append(f'车站第 {line} 行：站名或电报码无效')
            continue
        code, name = str(code).strip(), str(name).strip()
        code_by_name[name].add(code)
        stations[code] = {
            'code': code, 'name': name, 'pinyin': str(pinyin or '').strip().lower(),
            'initials': str(initials or '').strip().lower(),
            'longitude': longitude if isinstance(longitude, (int, float)) else None,
            'latitude': latitude if isinstance(latitude, (int, float)) else None,
        }
    return stations, code_by_name


def groups(sheet):
    """一条含车次和站序的首行开启一个模板，续行只填写经停数据。"""
    head = None
    stops = []
    for line, row in enumerate(sheet.iter_rows(min_row=2, max_col=15, values_only=True), 2):
        if row[0] and row[7] is not None:
            if head:
                yield head, stops
            head, stops = (line, row), []
        if head and row[7] is not None:
            stops.append((line, row))
    if head:
        yield head, stops


def parse_variant(head: tuple, rows: list, codes_by_name: dict) -> Variant:
    _, header = head
    code = str(header[0]).strip()
    category = str(header[5] or code[0]).strip()
    raw_id = str(header[14] or '').split('|')
    internal_number = (raw_id[1].strip() or None) if len(raw_id) > 1 else None
    days = str(header[13] or '').strip()
    source_stops = []
    previous = 0
    for index, (line, row) in enumerate(rows, 1):
        if row[7] != index:
            raise ValueError(f'第 {line} 行站序不连续')
        station_name = str(row[8] or '').strip()
        codes = codes_by_name.get(station_name, ())
        if len(codes) != 1:
            raise ValueError(f'第 {line} 行车站无法唯一匹配：{station_name}')
        arrival, previous = add_day_offset(clock_minute(row[9]), previous)
        departure, previous = add_day_offset(clock_minute(row[10]), previous)
        if (index > 1 and arrival is None) or (index < len(rows) and departure is None):
            raise ValueError(f'第 {line} 行缺少乘车所需时刻')
        source_stops.append(Stop(index, next(iter(codes)), arrival, departure))
    if len(source_stops) < 2:
        raise ValueError('少于两个经停站')
    fingerprint = repr((code, internal_number, days, source_stops))
    key = hashlib.sha256(fingerprint.encode()).hexdigest()
    return Variant(key, code, category, internal_number, days, tuple(source_stops))


def read_source(path: Path) -> tuple[dict, dict, dict]:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != SOURCE_SHA256:
        raise ValueError(f'工作簿与固定版本的 SHA-256 不一致：{digest}')
    book = load_workbook(path, read_only=True, data_only=True)
    warnings = []
    try:
        stations, by_name = station_rows(book['车站'], warnings)
        roster = {
            str(row[0]).strip() for row in book['车次'].iter_rows(min_row=2, max_col=1, values_only=True)
            if row[0]
        }
        variants = {}
        for head, stop_rows in groups(book['时刻表']):
            try:
                variant = parse_variant(head, stop_rows, by_name)
                variants[variant.source_key] = variant
            except ValueError as error:
                warnings.append(f'时刻表第 {head[0]} 行，{head[1][0]}：{error}')
    finally:
        book.close()
    if not stations or not variants:
        raise ValueError('工作簿中没有可导入的车站或时刻表')
    return stations, variants, {
        'source': SOURCE_LABEL, 'sha256': digest, 'roster_codes': len(roster), 'warnings': warnings,
    }


async def insert_batches(db: AsyncSession, model, rows: list[dict]):
    for offset in range(0, len(rows), 1000):
        await db.execute(insert(model), rows[offset:offset + 1000])


async def import_source(db: AsyncSession, path: Path, report_path: Path):
    stations, variants, report = read_source(path)
    report.update(await store_templates(db, stations, variants, SOURCE_LABEL))
    await db.commit()
    write_report(report_path, report)
    return report


async def store_templates(db: AsyncSession, stations: dict, variants: dict, source_label: str):
    station_rows = list(stations.values())
    for offset in range(0, len(stations), 500):
        statement = mysql_insert(Station).values(station_rows[offset:offset + 500])
        await db.execute(statement.on_duplicate_key_update(code=statement.inserted.code))
    station_ids = dict((await db.execute(select(Station.code, Station.id))).all())
    existing = set(await db.scalars(select(Schedule.source_key).where(Schedule.source_label == source_label)))
    new = {key: value for key, value in variants.items() if key not in existing}
    await insert_batches(db, Schedule, [{
        'source_key': item.source_key, 'internal_number': item.internal_number, 'code': item.code,
        'category': item.category, 'service_days': item.service_days, 'source_label': source_label,
    } for item in new.values()])
    keys = dict((await db.execute(select(Schedule.source_key, Schedule.id)
                                 .where(Schedule.source_label == source_label))).all())
    stops = [{
        'schedule_id': keys[key], 'seq': stop.seq, 'station_id': station_ids[stop.station_code],
        'arrival_minute': stop.arrival_minute, 'departure_minute': stop.departure_minute,
    } for key, variant in new.items() for stop in variant.stops]
    await insert_batches(db, ScheduleStop, stops)
    return dict(stations=len(stations), schedules=len(variants), new_schedules=len(new),
                stops=sum(len(variant.stops) for variant in variants.values()))


def write_report(report_path: Path, report: dict):
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
