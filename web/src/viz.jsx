import React, { useEffect, useRef } from 'react'
import maplibregl from 'maplibre-gl'
import * as echarts from 'echarts'
import cytoscape from 'cytoscape'

const OSM_STYLE = {
  version: 8,
  sources: { osm: { type: 'raster', tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
    tileSize: 256, attribution: '© OpenStreetMap' } },
  layers: [{ id: 'osm', type: 'raster', source: 'osm' }],
}

// Hotspot map: grid cells as graduated circles + DBSCAN cluster markers.
export function MapView({ cells = [], clusters = [], center = [76.9, 14.5], zoom = 6 }) {
  const ref = useRef(null)
  const mapRef = useRef(null)
  useEffect(() => {
    if (!ref.current) return
    const map = new maplibregl.Map({ container: ref.current, style: OSM_STYLE, center, zoom })
    mapRef.current = map
    map.on('load', () => {
      const max = Math.max(1, ...cells.map(c => c.count))
      map.addSource('cells', { type: 'geojson', data: {
        type: 'FeatureCollection',
        features: cells.map(c => ({ type: 'Feature', properties: { count: c.count },
          geometry: { type: 'Point', coordinates: [c.lng, c.lat] } })) } })
      map.addLayer({ id: 'heat', type: 'circle', source: 'cells', paint: {
        'circle-radius': ['interpolate', ['linear'], ['get', 'count'], 1, 6, max, 26],
        'circle-color': ['interpolate', ['linear'], ['get', 'count'], 1, '#4f8cff', max, '#f87272'],
        'circle-opacity': 0.55 } })
      if (cells.length) map.fitBounds(bounds(cells), { padding: 60, maxZoom: 13 })
      clusters.forEach(cl => {
        new maplibregl.Marker({ color: '#fbbd23' })
          .setLngLat([cl.lng, cl.lat])
          .setPopup(new maplibregl.Popup().setText(`Cluster: ${cl.count} incidents`))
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

// Monthly trend line.
export function TrendChart({ series = [] }) {
  const ref = useRef(null)
  useEffect(() => {
    if (!ref.current) return
    const chart = echarts.init(ref.current, 'dark')
    chart.setOption({
      backgroundColor: 'transparent',
      tooltip: { trigger: 'axis' },
      grid: { left: 50, right: 20, top: 30, bottom: 40 },
      xAxis: { type: 'category', data: series.map(s => s.month) },
      yAxis: { type: 'value' },
      series: [{ type: 'line', smooth: true, areaStyle: { opacity: 0.15 },
        data: series.map(s => s.count), lineStyle: { color: '#4f8cff' }, itemStyle: { color: '#4f8cff' } }],
    })
    const onR = () => chart.resize(); window.addEventListener('resize', onR)
    return () => { window.removeEventListener('resize', onR); chart.dispose() }
  }, [JSON.stringify(series)])
  return <div ref={ref} style={{ height: 360 }} />
}

// Criminal network graph (Cytoscape). Center node highlighted.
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
        { selector: 'node', style: { 'background-color': '#4f8cff', label: 'data(id)',
          color: '#cdd9f5', 'font-size': 8, width: 'mapData(deg,1,30,12,46)', height: 'mapData(deg,1,30,12,46)' } },
        { selector: 'node[?center]', style: { 'background-color': '#f87272', 'border-color': '#fff',
          'border-width': 2, 'font-size': 12, color: '#fff' } },
        { selector: 'edge', style: { width: 'mapData(w,1,10,1,5)', 'line-color': '#2a3654',
          'curve-style': 'haystack' } },
      ],
      layout: { name: 'cose', animate: false, nodeRepulsion: 8000, idealEdgeLength: 70 },
    })
    return () => cy.destroy()
  }, [JSON.stringify(data)])
  return <div id="cy" ref={ref} />
}
