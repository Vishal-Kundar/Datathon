import React, { useEffect, useRef } from 'react'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { GOLD, HOT, AMBER, REDUCED, COARSE, STAGE_BG } from './palette'

// Own chunk: maplibre-gl is ~200 kB gzip and is only needed once an answer produces
// a hotspot/FIR map. Kept out of the initial bundle (see viz/index.jsx).

// Dark, low-saturation basemap (CARTO dark raster). If venue wifi dies, tiles go blank but
// the data layers still draw on the dark canvas - DEMO MODE stays legible by design.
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
    { id: 'bg', type: 'background', paint: { 'background-color': STAGE_BG } },
    { id: 'base', type: 'raster', source: 'base', paint: { 'raster-opacity': 0.88 } },
  ],
}

function bounds(cells) {
  const b = new maplibregl.LngLatBounds()
  cells.forEach(c => b.extend([c.lng, c.lat]))
  return b
}

// Hotspot map on the stage: graduated gold-to-red circles + cluster markers.
export default function MapView({ cells = [], clusters = [], center = [76.6, 14.6], zoom = 6.2 }) {
  const ref = useRef(null)
  useEffect(() => {
    if (!ref.current) return
    const map = new maplibregl.Map({
      container: ref.current, style: DARK_STYLE, center, zoom,
      attributionControl: { compact: true },
      // On touch devices a one-finger drag must scroll the page, not pan a full-width
      // canvas the reader cannot get past. Two fingers still pan/zoom.
      cooperativeGestures: COARSE,
    })
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')

    // Draw on STYLE load, never on `load`.
    // `load` waits for the first visually complete frame, which means it waits on the CARTO
    // raster tiles. Measured 2026-07-21: with tiles stalled, `load` never fired at all, so
    // every hotspot layer and the fitBounds sat inside a callback that never ran and the map
    // showed an empty default view of Karnataka. That is backwards for a demo whose stated
    // fallback is "tiles go blank but the data layers still draw on the dark canvas" - the
    // data must not depend on the basemap. `style.load` is parse-only and needs no network.
    let drawn = false
    const draw = () => {
      if (drawn || !ref.current) return
      drawn = true
      // Floor of 2, not 1: the interpolate stops below are [1 -> small, max -> large], and if
      // every cell holds a single incident then max is 1, the two stops collide on the same
      // input, and MapLibre rejects the expression - which throws out of draw() and leaves the
      // map with no data layers at all. A single-case fir_lookup pin hits this exactly.
      const max = Math.max(2, ...cells.map(c => c.count || 0))
      map.addSource('cells', { type: 'geojson', data: {
        type: 'FeatureCollection',
        features: cells.map(c => ({ type: 'Feature',
          properties: { count: c.count, label: c.label || '', rank: 0 },
          geometry: { type: 'Point', coordinates: [c.lng, c.lat] } })) } })
      map.addLayer({ id: 'halo', type: 'circle', source: 'cells', paint: {
        'circle-radius': ['interpolate', ['linear'], ['get', 'count'], 1, 10, max, 38],
        'circle-color': ['interpolate', ['linear'], ['get', 'count'], 1, GOLD, max, HOT],
        'circle-opacity': 0.16, 'circle-blur': 0.6 } })
      map.addLayer({ id: 'heat', type: 'circle', source: 'cells', paint: {
        'circle-radius': ['interpolate', ['linear'], ['get', 'count'], 1, 5, max, 20],
        'circle-color': ['interpolate', ['linear'], ['get', 'count'], 1, GOLD, max, HOT],
        'circle-opacity': 0.75,
        'circle-stroke-width': 1, 'circle-stroke-color': STAGE_BG } })
      // A hotspot you cannot interrogate is decoration. Clicking a cell reports what it
      // actually contains, entirely from data already on the client: no extra backend call,
      // which matters because these are the queries that saturate the analytics container.
      const total = cells.reduce((s, c) => s + (c.count || 0), 0) || 1
      const popup = new maplibregl.Popup({ offset: 14, closeButton: true, maxWidth: '260px' })
      const showCell = (e) => {
        const f = e.features && e.features[0]
        if (!f) return
        const n = f.properties.count
        const [lng, lat] = f.geometry.coordinates
        const share = Math.round((n / total) * 100)
        popup.setLngLat([lng, lat]).setHTML(
          `<div style="font:600 13px system-ui;color:#20293a">${n} incident${n === 1 ? '' : 's'}</div>` +
          (f.properties.label
            ? `<div style="font:12px system-ui;color:#4c5670;margin-top:2px">${f.properties.label}</div>`
            : `<div style="font:12px system-ui;color:#4c5670;margin-top:2px">${share}% of the ${total} plotted here</div>`) +
          `<div style="font:11px ui-monospace,monospace;color:#8b93a7;margin-top:4px">` +
          `${lat.toFixed(4)}, ${lng.toFixed(4)}</div>` +
          `<div style="font:10.5px system-ui;color:#8b93a7;margin-top:5px;border-top:1px solid #e6dfd2;padding-top:4px">` +
          `Reported incidents, grid-binned. Not a prediction.</div>`
        ).addTo(map)
      }
      // Both layers are clickable: the halo is the big target and is what a thumb hits.
      for (const id of ['heat', 'halo']) {
        map.on('click', id, showCell)
        map.on('mouseenter', id, () => { map.getCanvas().style.cursor = 'pointer' })
        map.on('mouseleave', id, () => { map.getCanvas().style.cursor = '' })
      }

      // Padding must fit inside the container: a 70 px inset on a 360 px phone leaves
      // 220 px of usable width, and fitBounds throws/clamps oddly on narrow screens.
      const pad = Math.max(24, Math.min(70, Math.round(ref.current.clientWidth * 0.12)))
      if (cells.length) map.fitBounds(bounds(cells), { padding: pad, maxZoom: 12.5, animate: !REDUCED })
      clusters.forEach(cl => {
        new maplibregl.Marker({ color: AMBER })
          .setLngLat([cl.lng, cl.lat])
          .setPopup(new maplibregl.Popup({ offset: 18 }).setText(`Cluster: ${cl.count} incidents`))
          .addTo(map)
      })
    }
    // Idempotent via `drawn`, so wiring both events is safe and covers either naming.
    if (map.isStyleLoaded()) draw()
    else { map.once('style.load', draw); map.once('load', draw) }

    return () => map.remove()
  }, [JSON.stringify(cells), JSON.stringify(clusters)])
  return <div id="map" ref={ref} />
}
