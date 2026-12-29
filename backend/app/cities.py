"""车次罗盘快照中的铁路城市、站点归属和拼音索引。"""

import json
from pathlib import Path

CATALOG = json.loads((Path(__file__).parent / 'assets' / 'rail-cities.json').read_text(encoding='utf-8'))
CITY_CODES = {name: tuple(codes) for name, _, _, codes, _ in CATALOG}
STATION_CITY = {code: name for name, _, _, codes, _ in CATALOG for code in codes}
