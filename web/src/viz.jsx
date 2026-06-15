import React, { useEffect, useRef } from 'react'
import maplibregl from 'maplibre-gl'
import * as echarts from 'echarts'
import cytoscape from 'cytoscape'

// Brand palette (kept in sync with styles.css).
const ACCENT = '#2456e6'
const HOT = '#cf3636'
const WARN = '#e0900c'
const INK = '#1f2a40'
const GRID = '#eef1f6'
const AXIS = '#8593a8'

// Light, low-saturation basemap (CARTO Positron raster) so the data — not the map — carries colour.
const LIGHT_STYLE = {
  version: 8,
  sources: {
    base: {
      type: 'raster',
      tiles: ['https://a.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png',
              'https://b.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png'],
      tileSize: 256, attribution: '© OpenStreetMap, © CARTO',
    },
  },
  layers: [{ id: 'base', type: 'raster', source: 'base' }],
}

// Hotspot map: grid cells as graduated circles + DBSCAN cluster markers.
export function MapView({ cells = [], clusters = [], center = [76.9, 14.5], zoom = 6 }) {
  const ref = useRef(null)
  const mapRef = useRef(null)
  useEffect(() => {
    if (!ref.current) return
    const map = new maplibregl.Map({ container: ref.current, style: LIGHT_STYLE, center, zoom })
    mapRef.current = map
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    map.on('load', () => {
      const max = Math.max(1, ...cells.map(c => c.count))
      map.addSource('cells', { type: 'geojson', data: {
        type: 'FeatureCollection',
        features: cells.map(c => ({ type: 'Feature', properties: { count: c.count },
          geometry: { type: 'Point', coordinates: [c.lng, c.lat] } })) } })
      map.addLayer({ id: 'heat', type: 'circle', source: 'cells', paint: {
        'circle-radius': ['interpolate', ['linear'], ['get', 'count'], 1, 6, max, 26],
        'circle-color': ['interpolate', ['linear'], ['get', 'count'], 1, ACCENT, max, HOT],
        'circle-opacity': 0.6,
        'circle-stroke-width': 1, 'circle-stroke-color': '#ffffff', 'circle-stroke-opacity': 0.8 } })
      if (cells.length) map.fitBounds(bounds(cells), { padding: 60, maxZoom: 13 })
      clusters.forEach(cl => {
        new maplibregl.Marker({ color: WARN })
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

// Monthly trend line (light theme).
export function TrendChart({ series = [] }) {
  const ref = useRef(null)
  useEffect(() => {
    if (!ref.current) return
    const chart = echarts.init(ref.current)
    chart.setOption({
      backgroundColor: 'transparent',
      textStyle: { color: AXIS, fontFamily: 'Inter, sans-serif' },
      tooltip: { trigger: 'axis', backgroundColor: '#fff', borderColor: GRID, borderWidth: 1,
        textStyle: { color: INK }, extraCssText: 'box-shadow:0 6px 20px rgba(19,28,47,.12);' },
      grid: { left: 48, right: 20, top: 24, bottom: 36 },
      xAxis: { type: 'category', data: series.map(s => s.month), boundaryGap: false,
        axisLine: { lineStyle: { color: '#dfe4ee' } }, axisLabel: { color: AXIS },
        axisTick: { show: false } },
      yAxis: { type: 'value', splitLine: { lineStyle: { color: GRID } },
        axisLabel: { color: AXIS }, axisLine: { show: false } },
      series: [{
        type: 'line', smooth: true, symbol: 'circle', symbolSize: 6,
        data: series.map(s => s.count),
        lineStyle: { color: ACCENT, width: 2.5 },
        itemStyle: { color: ACCENT, borderColor: '#fff', borderWidth: 1.5 },
        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: 'rgba(36,86,230,.20)' }, { offset: 1, color: 'rgba(36,86,230,.02)' }]) },
      }],
    })
    const onR = () => chart.resize(); window.addEventListener('resize', onR)
    return () => { window.removeEventListener('resize', onR); chart.dispose() }
  }, [JSON.stringify(series)])
  return <div ref={ref} style={{ height: 360 }} />
}

// Criminal network graph (Cytoscape, light). Center node highlighted.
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
        { selector: 'node', style: { 'background-color': ACCENT, label: 'data(id)',
          color: INK, 'font-size': 8, 'font-family': 'Inter, sans-serif',
          'text-margin-y': -4, 'text-valign': 'top',
          width: 'mapData(deg,1,30,12,46)', height: 'mapData(deg,1,30,12,46)',
          'border-width': 1.5, 'border-color': '#ffffff' } },
        { selector: 'node[?center]', style: { 'background-color': HOT, 'border-color': '#ffffff',
          'border-width': 2.5, 'font-size': 12, 'font-weight': 'bold', color: HOT } },
        { selector: 'edge', style: { width: 'mapData(w,1,10,1,5)', 'line-color': '#c2cbdb',
          'curve-style': 'haystack', opacity: 0.8 } },
      ],
      layout: { name: 'cose', animate: false, nodeRepulsion: 8000, idealEdgeLength: 70 },
    })
    return () => cy.destroy()
  }, [JSON.stringify(data)])
  return <div id="cy" ref={ref} />
}
