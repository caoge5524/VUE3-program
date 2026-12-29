"""读取固定版本的车次罗盘时刻表和站名坐标。"""

import hashlib
import json
import re
from pathlib import Path

from .importer import Stop, Variant

COMMIT = '5a4e0c5420770f0ec3e88d044e30c3bcc00d0bf5'
SOURCE_LABEL = '车次罗盘 · 2026-12-29'
BASE_URL = f'https://raw.githubusercontent.com/et4f/train-compass/{COMMIT}'
SNAPSHOT = ('train-compass-20261229.json', f'{BASE_URL}/data/app.json',
            '8a58ee7ed623b73aa74bd57cdba63e470ad11916a2f4cb6234e2121eee162ddc')
COORDINATES = ('train-compass-station-geo.json', f'{BASE_URL}/data/station-geo.json',
               'bc2da32f54a0671a99f7e28a052542fd9cd287c65c981e0074600b7a55440972')
STATION_NAMES = ('12306-station-names.js', 'https://kyfw.12306.cn/otn/resources/js/framework/station_name.js', None)


def verified_json(directory: Path, asset: tuple) -> dict:
    filename, _, expected = asset
    raw = (directory / filename).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f'{filename} 的 SHA-256 与固定版本不符')
    return json.loads(raw)


def station_pronunciation(path: Path) -> dict:
    if not path.is_file():
        return {}
    entries = (row.split('|') for row in path.read_text(encoding='utf-8-sig').split('@'))
    return {row[2]: (row[1], row[3], row[4]) for row in entries
            if len(row) >= 6 and re.fullmatch(r'[A-Z]{3}', row[2])}


def parse_variant(train: dict, stations: dict, dates: list[str], masks: dict) -> Variant:
    code, internal = train['c'], train['n']
    raw_stops = train['s']
    if len(raw_stops) < 2:
        raise ValueError('少于两个经停站')
    if not re.fullmatch(r'[A-Z]?[0-9]+', code):
        raise ValueError('车次编号不规范')
    stops = []
    last_minute = 0
    for seq, (station, arrival, departure, *_) in enumerate(raw_stops, 1):
        if station not in stations:
            raise ValueError(f'找不到车站 {station}')
        if (seq > 1 and arrival is None) or (seq < len(raw_stops) and departure is None):
            raise ValueError(f'{station} 缺少乘车时刻')
        for minute in (arrival, departure):
            if minute is not None:
                if type(minute) is not int or not last_minute <= minute <= 7 * 1440:
                    raise ValueError(f'{station} 到发时间无效')
                last_minute = minute
        stops.append(Stop(seq, station, arrival, departure))
    mask = masks.get(internal)
    # m 仅用于快照范围外的演示推演。快照中有逐日记录时，用记录覆盖星期规则。
    observed = {day: bool(mask & (1 << i)) for i, day in enumerate(dates)} if mask is not None else {}
    service = json.dumps({'weekdays': train.get('m'), 'dates': observed}, separators=(',', ':'))
    key = hashlib.sha256(f'{SOURCE_LABEL}:{internal}'.encode()).hexdigest()
    return Variant(key, code, code[0] if code[0].isalpha() else '普速', internal, service, tuple(stops))


def read_compass(directory: Path) -> tuple[dict, dict, dict]:
    source = verified_json(directory, SNAPSHOT)
    geo = verified_json(directory, COORDINATES)
    spelling = station_pronunciation(directory / STATION_NAMES[0])
    stations = {}
    for code, (name, *_) in source['stations'].items():
        official_name, pinyin, initials = spelling.get(code, (None, '', ''))
        lon, lat = geo.get(name, [None, None])
        stations[code] = {
            'code': code, 'name': name, 'longitude': lon, 'latitude': lat,
            'pinyin': pinyin if official_name == name else '',
            'initials': initials if official_name == name else '',
        }

    warnings = []
    variants = {}
    dates, masks = source['samples']['dates'], source['samples']['masks']
    for train in source['trains']:
        try:
            item = parse_variant(train, stations, dates, masks)
            variants[item.source_key] = item
        except ValueError as error:
            warnings.append(f"{train['c']} ({train['n']})：{error}")
    if not variants:
        raise ValueError('快照中没有可导入的时刻表')
    return stations, variants, {
        'source': SOURCE_LABEL, 'commit': COMMIT, 'sha256': SNAPSHOT[2],
        'coordinate_sha256': COORDINATES[2], 'snapshot_generated': source['meta']['generated'],
        'located_stations': sum(entry['longitude'] is not None for entry in stations.values()),
        'stations_with_pinyin': sum(bool(entry['pinyin']) for entry in stations.values()),
        'warnings': warnings,
    }
