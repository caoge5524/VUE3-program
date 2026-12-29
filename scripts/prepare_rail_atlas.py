"""Prepare local map data from a pinned atlas export and Natural Earth boundaries."""

import argparse
import json
from pathlib import Path


def feature_collection(features):
    return {'type': 'FeatureCollection', 'features': features}


def keep_properties(feature, names):
    return {**feature, 'properties': {key: feature['properties'][key] for key in names if key in feature['properties']}}


def section(text, name):
    return json.JSONDecoder().raw_decode(text.split(f'window.{name} = ', 1)[1])[0]


def local_boundaries(path, provinces=False):
    source = json.loads(path.read_bytes())
    lines = []
    for feature in source['features']:
        p = feature['properties']
        if provinces and p.get('ADM0_A3') != 'CHN':
            continue
        if not provinces and p.get('FCLASS_CN') == 'Unrecognized':
            continue
        geometry = feature['geometry']
        source_lines = [geometry['coordinates']] if geometry['type'] == 'LineString' else geometry['coordinates']
        for line in source_lines:
            if any(60 <= x <= 151 and 8 <= y <= 62 for x, y, *_ in line):
                lines.append([[round(x, 4), round(y, 4)] for x, y, *_ in line])
    return feature_collection([{'type': 'Feature', 'properties': {},
                                'geometry': {'type': 'MultiLineString', 'coordinates': lines}}])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('export', type=Path, help='rail-map-cn map.html')
    parser.add_argument('countries', type=Path, help='Natural Earth ne_50m_admin_0_boundary_lines_land.geojson')
    parser.add_argument('provinces', type=Path, help='Natural Earth ne_50m_admin_1_states_provinces_lines.geojson')
    parser.add_argument('--output', type=Path, default=Path('frontend/public/rail-atlas'))
    args = parser.parse_args()
    atlas = section(args.export.read_text(encoding='utf-8'), 'ATLAS')
    directory = args.output
    directory.mkdir(parents=True, exist_ok=True)

    index = {
        'lines': [{
            **{key: line[key] for key in ('id', 'name', 'speed', 'type', 'tier', 'traffic')},
            'stations': [station['id'] for station in line['stations']],
        } for line in atlas['lines']],
        'stations': [{
            **{key: station.get(key) for key in ('id', 'name', 'province', 'city', 'tele', 'py', 'abbr', 'tier', 'rank')},
            'coordinates': [station['lon'], station['lat']],
        } for station in atlas['stations']],
    }
    basemap = {key: atlas['basemap'][key] for key in
               ('land', 'rivers', 'lakes', 'riverLabels', 'provinceLabels', 'cityLabels', 'countyLabels')}
    basemap['nation'] = local_boundaries(args.countries)
    basemap['provinces'] = local_boundaries(args.provinces, provinces=True)
    layers = {
        **basemap,
        'rail': feature_collection([keep_properties(feature, ('k', 'n', 's'))
                                    for feature in atlas['rail']['features']]),
        'lineLabels': feature_collection([keep_properties(feature, ('k', 'n', 's', 'z', 'r'))
                                          for feature in atlas['lineLabels']['features']
                                          if feature['properties']['i'] == 0]),
        'junctions': atlas['junctions']['links'],
    }
    for name, data in [('index', index), ('layers', layers)]:
        (directory / f'{name}.json').write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '\n',
                                               encoding='utf-8', newline='\n')


if __name__ == '__main__':
    main()
