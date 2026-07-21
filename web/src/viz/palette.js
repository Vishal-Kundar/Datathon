// Stage palette (kept in sync with styles.css - the dark stage carries the drama,
// the data carries the colour). Shared by every lazily-loaded viz chunk.
export const GOLD = '#d9a441'
export const HOT = '#ff5f56'
export const AMBER = '#ffb020'
export const STAGE_TEXT = '#c9d6ec'
export const STAGE_MUTED = '#7d8fae'
export const STAGE_GRID = 'rgba(148,173,214,.12)'
export const STAGE_BG = '#0b1220'

export const REDUCED = typeof window !== 'undefined' &&
  window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches

// Coarse pointer = phone/tablet. Drives cooperative map gestures so a one-finger
// drag scrolls the PAGE instead of being swallowed by a full-width canvas.
export const COARSE = typeof window !== 'undefined' &&
  window.matchMedia && window.matchMedia('(pointer: coarse)').matches

export const CHART_BASE = {
  backgroundColor: 'transparent',
  textStyle: { color: STAGE_MUTED, fontFamily: 'Inter, "Noto Sans Kannada", sans-serif' },
  tooltip: {
    trigger: 'axis', backgroundColor: '#16233a', borderColor: STAGE_GRID, borderWidth: 1,
    textStyle: { color: STAGE_TEXT }, confine: true,
  },
}

// The stage container changes size without a window resize (mobile shows/hides it,
// the URL bar collapses, the device rotates). ECharts/Cytoscape only redraw when told,
// so observe the ELEMENT, not the window.
export function observeResize(el, cb) {
  if (typeof ResizeObserver === 'undefined') {
    window.addEventListener('resize', cb)
    return () => window.removeEventListener('resize', cb)
  }
  const ro = new ResizeObserver(() => cb())
  ro.observe(el)
  return () => ro.disconnect()
}
