import React, { useEffect, useRef } from 'react'
import cytoscape from 'cytoscape'
import { GOLD, HOT, STAGE_MUTED, STAGE_BG, observeResize } from './palette'

// Own chunk: cytoscape is ~120 kB gzip, needed only for co-offender network answers.

// Criminal network graph on the stage. Center node burns red.
export default function NetworkGraph({ data }) {
  const ref = useRef(null)
  useEffect(() => {
    if (!ref.current || !data || !data.nodes) return
    const el = ref.current
    const narrow = el.clientWidth < 560
    const cy = cytoscape({
      container: el,
      elements: [
        ...data.nodes.map(n => ({ data: { id: n.id, deg: n.degree, center: n.is_center } })),
        ...data.edges.map(e => ({ data: { source: e.source, target: e.target, w: e.weight,
          types: (e.types || []).join(',') } })),
      ],
      style: [
        { selector: 'node', style: { 'background-color': GOLD, label: 'data(id)',
          color: STAGE_MUTED, 'font-size': narrow ? 7 : 8, 'font-family': 'Inter, sans-serif',
          'text-margin-y': -4, 'text-valign': 'top',
          width: `mapData(deg,1,30,${narrow ? 9 : 12},${narrow ? 30 : 44})`,
          height: `mapData(deg,1,30,${narrow ? 9 : 12},${narrow ? 30 : 44})`,
          'border-width': 1.5, 'border-color': STAGE_BG } },
        { selector: 'node[?center]', style: { 'background-color': HOT, 'border-color': '#ffd9d6',
          'border-width': 2.5, 'font-size': narrow ? 10 : 12, 'font-weight': 'bold', color: HOT } },
        { selector: 'edge', style: { width: 'mapData(w,1,10,1,4.5)', 'line-color': '#33456a',
          'curve-style': 'haystack', opacity: 0.85 } },
      ],
      layout: { name: 'cose', animate: false,
        nodeRepulsion: narrow ? 4000 : 8000, idealEdgeLength: narrow ? 42 : 70,
        padding: narrow ? 12 : 30 },
    })
    // Cytoscape sizes its canvas once. Without this the graph is a blank box after a
    // rotation or when the container only becomes visible after an answer arrives.
    const stop = observeResize(el, () => { cy.resize(); cy.fit(undefined, narrow ? 12 : 30) })
    return () => { stop(); cy.destroy() }
  }, [JSON.stringify(data)])
  return <div id="cy" ref={ref} />
}
