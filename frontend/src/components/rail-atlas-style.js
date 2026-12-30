export const speeds = [
  { value: 350, color: '#b73526', label: '高速动车' },
  { value: 300, color: '#d75c28', label: '高速铁路' },
  { value: 250, color: '#c7911c', label: '快速客运' },
  { value: 200, color: '#458360', label: '快速铁路' },
  { value: 160, color: '#5e4a78', label: '客货共线' },
  { value: 140, color: '#806794', label: '快速干线' },
  { value: 120, color: '#905e80', label: '普速铁路' },
  { value: 80, color: '#958675', label: '支线铁路' },
]

export const featureCollection = (features = []) => ({ type: 'FeatureCollection', features })
export const feature = (type, coordinates, properties = {}) =>
  ({ type: 'Feature', properties, geometry: { type, coordinates } })

const speedColor = ['match', ['get', 's'], ...speeds.flatMap(({ value, color }) => [value, color]), '#958675']
const strokeWidths = ['interpolate', ['linear'], ['zoom'], 3, .85, 6, 1.6, 10, 3.4, 14, 5.8]
const roundStroke = { 'line-cap': 'round', 'line-join': 'round' }
const fontStack = ['noto']

const polygon = (id, source, color) => ({ id, source, type: 'fill', paint: { 'fill-color': color } })
const line = (id, source, paint, extra = {}) => ({ id, source, type: 'line', layout: roundStroke, paint, ...extra })
const circle = (id, source, paint, extra = {}) => ({ id, source, type: 'circle', paint, ...extra })

const stationBands = [
  { tier: 1, min: 2.7, text: 4.3, radius: 3.6 },
  { tier: 2, min: 4.5, text: 5.65, radius: 2.9 },
  { tier: 3, min: 5.9, text: 6.9, radius: 2.3 },
  { tier: 4, min: 7.2, text: 8.5, radius: 1.7 },
]

export const stationDotIds = stationBands.map(({ tier }) => `atlas-station-${tier}`)
export const stationLayerIds = [...stationDotIds, ...stationBands.map(({ tier }) => `atlas-station-name-${tier}`)]

export function atlasStyle(layers, stations, glyphs, dark) {
  const dots = stations.map((station) => feature('Point', station.coordinates,
    { id: station.id, n: station.name, tier: station.tier, rank: -station.rank }))
  const sources = Object.fromEntries(Object.entries({
    ...layers, stations: featureCollection(dots), selected: featureCollection(), order: featureCollection(),
    stop: featureCollection(),
  }).map(([id, data]) => [id, { type: 'geojson', data }]))

  return { version: 8, glyphs, sources, layers: atlasLayers(dark) }
}

export function atlasLayers(dark) {
  const paper = dark ? '#283833' : '#f4eee0'
  const placeName = dark ? '#c6c9bd' : '#6c6c60'
  const stationInk = dark ? '#dce8df' : '#3b382e'
  const journeyInk = dark ? '#ff9a86' : '#a83124'

  function label(id, source, color, minzoom, layout = {}, extra = {}) {
    return {
      id, source, minzoom, type: 'symbol', ...extra,
      layout: { 'text-field': ['get', 'n'], 'text-font': fontStack, 'text-size': 11, 'text-padding': 4, ...layout },
      paint: { 'text-color': color, 'text-halo-color': paper, 'text-halo-width': 1.6 },
    }
  }

  return [
    { id: 'sea', type: 'background', paint: { 'background-color': dark ? '#12282f' : '#d5e2df' } },
    polygon('atlas-land', 'land', dark ? '#273631' : '#eee7d9'),
    polygon('atlas-lakes', 'lakes', dark ? '#173942' : '#c7dcdb'),
    line('atlas-rivers', 'rivers', {
      'line-color': ['case', ['<=', ['get', 'r'], 3], dark ? '#6c9fab' : '#629399', dark ? '#436773' : '#a8c7c7'],
      'line-width': ['case', ['<=', ['get', 'r'], 3], 1.15, .55],
    }),
    line('atlas-province-border', 'provinces', {
      'line-color': dark ? '#819387' : '#a18f79', 'line-width': .8, 'line-opacity': .78, 'line-dasharray': [3, 2],
    }),
    line('atlas-national-border', 'nation', { 'line-color': dark ? '#a1ab9a' : '#786653', 'line-width': 1.15 }),
    label('atlas-province-name', 'provinceLabels', dark ? '#c7b89e' : '#88755c', 2.5, {
      'text-size': 14, 'text-letter-spacing': .2,
    }, { maxzoom: 6.2 }),
    label('atlas-capital-name', 'cityLabels', placeName, 3.1, {
      'text-size': 10, 'text-variable-anchor': ['top', 'bottom', 'left', 'right'], 'text-radial-offset': .35,
    }, { filter: ['==', ['get', 'capital'], 1], maxzoom: 5.6 }),
    label('atlas-city-name', 'cityLabels', placeName, 5.6, {
      'text-size': 10, 'text-variable-anchor': ['top', 'bottom', 'left', 'right'], 'text-radial-offset': .35,
    }),
    label('atlas-county-name', 'countyLabels', dark ? placeName : '#807569', 7.6, {
      'text-size': 10, 'text-variable-anchor': ['top', 'bottom', 'left', 'right'],
    }),
    label('atlas-river-name', 'riverLabels', dark ? '#a1cddd' : '#4d7d83', 3.15, { 'text-size': 10 }, { maxzoom: 8 }),
    line('atlas-junctions', 'junctions', { 'line-color': '#827667', 'line-width': 1.15, 'line-opacity': .65 }, { minzoom: 7 }),
    line('atlas-rail-casing', 'rail', { 'line-color': dark ? '#718275' : paper, 'line-width': ['interpolate', ['linear'], ['zoom'], 3, 1.6, 8, 3.7, 13, 7.2] }),
    line('atlas-rail', 'rail', { 'line-color': speedColor, 'line-width': strokeWidths, 'line-opacity': .94 }, {
      layout: { ...roundStroke, 'line-sort-key': ['get', 's'] },
    }),
    line('atlas-rail-hit', 'rail', { 'line-color': 'rgba(0,0,0,0)', 'line-width': 13 }),
    line('atlas-selected-case', 'selected', { 'line-color': '#fff9eb', 'line-width': 8 }),
    line('atlas-selected-line', 'selected', { 'line-color': '#332a21', 'line-width': 3.4, 'line-dasharray': [1.3, 1.3] }),
    label('atlas-line-names', 'lineLabels', dark ? stationInk : speedColor, 2.9, {
      'text-field': ['format', ['get', 'n'], {}, '\n', {}, ['concat', ['to-string', ['get', 's']], ' km/h'], { 'font-scale': .75 }],
      'text-size': ['interpolate', ['linear'], ['zoom'], 3, 10, 8, 13],
      'text-padding': 22, 'text-rotate': ['get', 'r'], 'symbol-sort-key': ['*', ['get', 's'], -1],
    }),
    ...stationBands.flatMap(({ tier, min, text, radius }) => {
      const filter = ['==', ['get', 'tier'], tier]
      return [
        circle(`atlas-station-${tier}`, 'stations', {
          'circle-radius': ['interpolate', ['linear'], ['zoom'], min, radius, 12, radius + 2],
          'circle-color': '#fcf7e9', 'circle-stroke-color': '#443c31', 'circle-stroke-width': tier === 1 ? 1.25 : .8,
        }, { minzoom: min, filter }),
        label(`atlas-station-name-${tier}`, 'stations', stationInk, text, {
          'text-size': 11, 'text-variable-anchor': ['top', 'bottom', 'left', 'right'], 'text-radial-offset': .55,
          'symbol-sort-key': ['get', 'rank'],
        }, { filter }),
      ]
    }),
    line('atlas-order-case', 'order', { 'line-color': dark ? paper : '#fff7e5', 'line-width': 8 }),
    line('atlas-order-path', 'order', { 'line-color': journeyInk, 'line-width': 4.5, 'line-dasharray': [2, 1] }),
    circle('atlas-order-points', 'order', {
      'circle-radius': 5, 'circle-color': dark ? paper : '#fff8e8', 'circle-stroke-width': 2, 'circle-stroke-color': journeyInk,
    }),
    label('atlas-order-labels', 'order', dark ? journeyInk : '#902c20', 2, { 'text-offset': [0, 1.1], 'text-size': 12 }, {
      filter: ['all', ['==', ['geometry-type'], 'Point'], ['==', ['get', 'terminal'], true]],
    }),
    circle('atlas-selected-point', 'stop', {
      'circle-radius': 7, 'circle-color': '#b73526', 'circle-stroke-color': '#fff8e8', 'circle-stroke-width': 2,
    }),
  ]
}
