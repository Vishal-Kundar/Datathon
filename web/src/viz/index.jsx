import { lazy } from 'react'

// Lazy barrel. maplibre + echarts + cytoscape were 2.4 MB raw / 760 kB gzip of the
// SINGLE initial chunk, which on a phone is several seconds of blank dark screen before
// React ever mounts. None of it is needed until an answer produces a visualization, so
// each library now loads on demand (and is prefetched during idle time - see prefetchViz).

export const MapView = lazy(() => import('./map.jsx'))
export const NetworkGraph = lazy(() => import('./network.jsx'))
export const TrendChart = lazy(() => import('./charts.jsx').then(m => ({ default: m.TrendChart })))
export const BarChart = lazy(() => import('./charts.jsx').then(m => ({ default: m.BarChart })))

// Warm the chunks once the page is interactive so demo day never pays the fetch twice:
// the first question feels instant, but the first PAINT never waited for these bytes.
let warmed = false
export function prefetchViz() {
  if (warmed) return
  warmed = true
  // Swallow rejections: a prefetch is best-effort, and an un-caught import() failure surfaces
  // as an unhandled promise rejection (and a dev-server error overlay) for something the user
  // never asked for. A real failure at USE time is still caught by VizBoundary in App.jsx.
  const swallow = p => p.catch(() => {})
  const go = () => {
    swallow(import('./map.jsx')); swallow(import('./charts.jsx')); swallow(import('./network.jsx'))
  }
  if (typeof requestIdleCallback === 'function') requestIdleCallback(go, { timeout: 4000 })
  else setTimeout(go, 1500)
}
