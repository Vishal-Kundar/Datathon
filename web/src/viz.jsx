import React, { useEffect, useRef } from 'react'
import maplibregl from 'maplibre-gl'
import * as echarts from 'echarts'
import cytoscape from 'cytoscape'

// Stage palette (kept in sync with styles.css — the dark stage carries the drama,
// the data carries the colour).
const GOLD = '#d9a441'
const HOT = '#ff5f56'
const AMBER = '#ffb020'
const STAGE_TEXT = '#c9d6ec'
const STAGE_MUTED = '#7d8fae'
const STAGE_GRID = 'rgba(148,173,214,.12)'

const REDUCED = typeof window !== 'undefined' &&
  window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches

// Dark, low-saturation basemap (CARTO dark raster). If venue wifi dies, tiles go blank but
// the data layers still draw on the dark canvas — DEMO MODE stays legible by design.
const DARK_STYLE = {
  version: 8,
  sources: {
    base: {
      type: 'raster',
      tiles: ['https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png',
              'https://b.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png'],
      tileSize: 256, attribution: '© OpenStreetMap, © CARTO',
    },
  },
  layers: [
    { id: 'bg', type: 'background', paint: { 'background-color': '#0b1220' } },
    { id: 'base', type: 'raster', source: 'base', paint: { 'raster-opacity': 0.88 } },
  ],
}

// Hotspot map on the stage: graduated gold-to-red circles + cluster markers.
export function MapView({ cells = [], clusters = [], center = [76.6, 14.6], zoom = 6.2 }) {
  const ref = useRef(null)
  useEffect(() => {
    if (!ref.current) return
    const map = new maplibregl.Map({ container: ref.current, style: DARK_STYLE, center, zoom,
      attributionControl: { compact: true } })
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    map.on('load', () => {
      const max = Math.max(1, ...cells.map(c => c.count))
      map.addSource('cells', { type: 'geojson', data: {
        type: 'FeatureCollection',
        features: cells.map(c => ({ type: 'Feature', properties: { count: c.count },
          geometry: { type: 'Point', coordinates: [c.lng, c.lat] } })) } })
      map.addLayer({ id: 'halo', type: 'circle', source: 'cells', paint: {
        'circle-radius': ['interpolate', ['linear'], ['get', 'count'], 1, 10, max, 38],
        'circle-color': ['interpolate', ['linear'], ['get', 'count'], 1, GOLD, max, HOT],
        'circle-opacity': 0.16, 'circle-blur': 0.6 } })
      map.addLayer({ id: 'heat', type: 'circle', source: 'cells', paint: {
        'circle-radius': ['interpolate', ['linear'], ['get', 'count'], 1, 5, max, 20],
        'circle-color': ['interpolate', ['linear'], ['get', 'count'], 1, GOLD, max, HOT],
        'circle-opacity': 0.75,
        'circle-stroke-width': 1, 'circle-stroke-color': '#0b1220' } })
      if (cells.length) map.fitBounds(bounds(cells), { padding: 70, maxZoom: 12.5, animate: !REDUCED })
      clusters.forEach(cl => {
        new maplibregl.Marker({ color: AMBER })
          .setLngLat([cl.lng, cl.lat])
          .setPopup(new maplibregl.Popup({ offset: 18 }).setText(`Cluster: ${cl.count} incidents`))
          .addTo(map)
      })
    })
    return () => map.remove()
  }, [JSON.stringify(cells), JSON.stringify(clusters)])
  return <div id="map" ref={ref} />
}

function bounds(cells) {
  const b = new maplibregl.LngLatBounds()
  cells.forEach(c => b.extend([c.lng, c.lat]))
  return b
}

const CHART_BASE = {
  backgroundColor: 'transparent',
  textStyle: { color: STAGE_MUTED, fontFamily: 'Inter, "Noto Sans Kannada", sans-serif' },
  tooltip: { trigger: 'axis', backgroundColor: '#16233a', borderColor: STAGE_GRID, borderWidth: 1,
    textStyle: { color: STAGE_TEXT } },
}

// Monthly trend line on the stage.
export function TrendChart({ series = [] }) {
  const ref = useRef(null)
  useEffect(() => {
    if (!ref.current) return
    const chart = echarts.init(ref.current)
    chart.setOption({
      ...CHART_BASE,
      grid: { left: 52, right: 26, top: 30, bottom: 40 },
      xAxis: { type: 'category', data: series.map(s => s.month), boundaryGap: false,
        axisLine: { lineStyle: { color: STAGE_GRID } }, axisLabel: { color: STAGE_MUTED },
        axisTick: { show: false } },
      yAxis: { type: 'value', splitLine: { lineStyle: { color: STAGE_GRID } },
        axisLabel: { color: STAGE_MUTED }, axisLine: { show: false } },
      series: [{
        type: 'line', smooth: true, symbol: 'circle', symbolSize: 5,
        data: series.map(s => s.count), animation: !REDUCED,
        lineStyle: { color: GOLD, width: 2.5 },
        itemStyle: { color: GOLD, borderColor: '#0b1220', borderWidth: 1.5 },
        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: 'rgba(217,164,65,.28)' }, { offset: 1, color: 'rgba(217,164,65,.02)' }]) },
      }],
    })
    const onR = () => chart.resize(); window.addEventListener('resize', onR)
    return () => { window.removeEventListener('resize', onR); chart.dispose() }
  }, [JSON.stringify(series)])
  return <div className="stage-chart" ref={ref} />
}

// Horizontal bars (disposal funnel, resource load) on the stage.
export function BarChart({ items = [], valueKey = 'n', labelKey = 'outcome', colors }) {
  const ref = useRef(null)
  useEffect(() => {
    if (!ref.current) return
    const chart = echarts.init(ref.current)
    const palette = colors || [GOLD, HOT, AMBER, STAGE_MUTED, '#38c172']
    chart.setOption({
      ...CHART_BASE,
      grid: { left: 190, right: 40, top: 26, bottom: 30 },
      xAxis: { type: 'value', splitLine: { lineStyle: { color: STAGE_GRID } },
        axisLabel: { color: STAGE_MUTED } },
      yAxis: { type: 'category', data: items.map(i => i[labelKey]).reverse(),
        axisLine: { lineStyle: { color: STAGE_GRID } },
        axisLabel: { color: STAGE_TEXT, fontSize: 12, width: 170, overflow: 'truncate' } },
      series: [{
        type: 'bar', animation: !REDUCED, barMaxWidth: 26,
        data: items.map((it, i) => ({
          value: it[valueKey],
          itemStyle: { color: palette[i % palette.length], borderRadius: [0, 4, 4, 0] },
        })).reverse(),
        label: { show: true, position: 'right', color: STAGE_TEXT, fontSize: 11.5 },
      }],
    })
    const onR = () => chart.resize(); window.addEventListener('resize', onR)
    return () => { window.removeEventListener('resize', onR); chart.dispose() }
  }, [JSON.stringify(items)])
  return <div className="stage-chart" ref={ref} />
}

// Criminal network graph on the stage. Center node burns red.
export function NetworkGraph({ data }) {
  const ref = useRef(null)
  useEffect(() => {
    if (!ref.current || !data || !data.nodes) return
    const cy = cytoscape({
      container: ref.current,
      elements: [
        ...data.nodes.map(n => ({ data: { id: n.id, deg: n.degree, center: n.is_center } })),
        ...data.edges.map(e => ({ data: { source: e.source, target: e.target, w: e.weight,
          types: (e.types || []).join(',') } })),
      ],
      style: [
        { selector: 'node', style: { 'background-color': GOLD, label: 'data(id)',
          color: STAGE_MUTED, 'font-size': 8, 'font-family': 'Inter, sans-serif',
          'text-margin-y': -4, 'text-valign': 'top',
          width: 'mapData(deg,1,30,12,44)', height: 'mapData(deg,1,30,12,44)',
          'border-width': 1.5, 'border-color': '#0b1220' } },
        { selector: 'node[?center]', style: { 'background-color': HOT, 'border-color': '#ffd9d6',
          'border-width': 2.5, 'font-size': 12, 'font-weight': 'bold', color: HOT } },
        { selector: 'edge', style: { width: 'mapData(w,1,10,1,4.5)', 'line-color': '#33456a',
          'curve-style': 'haystack', opacity: 0.85 } },
      ],
      layout: { name: 'cose', animate: false, nodeRepulsion: 8000, idealEdgeLength: 70 },
    })
    return () => cy.destroy()
  }, [JSON.stringify(data)])
  return <div id="cy" ref={ref} />
}
