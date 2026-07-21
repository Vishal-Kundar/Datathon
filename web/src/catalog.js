import CATALOG from '../../nl-routing/templates.json'
import DEFAULTS from './template-defaults.json'
import I18N from './catalog-i18n.json'

// The router's OWN template file is the source of truth for what this system can answer,
// so the browsable catalogue is generated from it rather than restated here. Add a 16th
// template to nl-routing/templates.json and it appears in Browse automatically; there is
// no second list to keep in sync.
//
// This is the whole argument for template-anchored NL made visible: the capability surface
// is finite and enumerable. A text-to-SQL system cannot show you this page because it does
// not know what it can answer.

export const CATALOG_VERSION = CATALOG.version

// Slot defaults for a one-tap run, and the templates that must NOT run from a tap.
// Both live in template-defaults.json because the offline cache builder
// (web/scripts/freeze_execute_cache.mjs) reads the same file: if the UI sent different
// slots than the ones the frozen answers were built with, the demo fallback would silently
// answer a different question than the card promises.
//
// fir_lookup needs a specific case number and has no sensible default.
// repeat_offender_profile emits INDIVIDUAL output, which the project's stated ethics
// position puts behind a human-confirmation gate: a browsable catalogue must not let
// someone generate a person dossier by idly clicking a tile.
const DEFAULT_SLOTS = DEFAULTS.defaultSlots || {}
const NEEDS_INPUT = DEFAULTS.needsInput || {}

const FAMILY_ORDER = [
  'hotspot_temporal', 'pattern', 'network', 'profiling',
  'socio_economic', 'resource', 'officer_workflow',
]

// Kannada labels here are MACHINE-DRAFT, consistent with the chrome strings in App.jsx,
// and flagged for native review before submission.
export const FAMILY_LABELS = {
  en: {
    hotspot_temporal: 'Geospatial & temporal',
    pattern: 'Patterns & trends',
    network: 'Network & link analysis',
    profiling: 'Profiling & demographics',
    socio_economic: 'Socio-economic',
    resource: 'Resource & workload',
    officer_workflow: 'Officer workflow',
  },
  kn: {
    hotspot_temporal: 'ಭೌಗೋಳಿಕ ಮತ್ತು ಕಾಲಿಕ',
    pattern: 'ಮಾದರಿ ಮತ್ತು ಪ್ರವೃತ್ತಿ',
    network: 'ಜಾಲ ವಿಶ್ಲೇಷಣೆ',
    profiling: 'ಪ್ರೊಫೈಲಿಂಗ್ ಮತ್ತು ಜನಸಂಖ್ಯಾಶಾಸ್ತ್ರ',
    socio_economic: 'ಸಾಮಾಜಿಕ-ಆರ್ಥಿಕ',
    resource: 'ಸಂಪನ್ಮೂಲ ಮತ್ತು ಕೆಲಸದ ಹೊರೆ',
    officer_workflow: 'ಅಧಿಕಾರಿ ಕೆಲಸದ ಹರಿವು',
  },
}

// OUT_OF_SCOPE is the refusal path, not something a user can run.
export const TEMPLATES = (CATALOG.templates || [])
  .filter(t => t.id !== 'OUT_OF_SCOPE')
  .map(t => ({
    id: t.id,
    name: t.name || t.id,
    family: t.family || 'pattern',
    description: t.description || '',
    fairnessFlag: !!t.fairness_flag,
    routesTo: t.routes_to || 'analytics',
    example: (t.examples && t.examples.en && t.examples.en[0]) || '',
    // Per-language examples come straight from the router's own file, so a Kannada speaker is
    // offered Kannada questions rather than English ones they then have to translate.
    examples: { en: (t.examples && t.examples.en) || [], kn: (t.examples && t.examples.kn) || [] },
    slots: DEFAULT_SLOTS[t.id] || {},
    needsInput: NEEDS_INPUT[t.id] || null,
  }))

export const TEMPLATE_COUNT = TEMPLATES.length

// Localized name/description for a template, falling back to the English from templates.json
// when a translation is absent. Falling back beats rendering an empty card.
export function localize(tpl, lang) {
  const tr = (I18N[lang] || {})[tpl.id]
  if (!tr) return tpl
  return { ...tpl, name: tr.name || tpl.name, description: tr.description || tpl.description }
}

export function groupedTemplates() {
  const seen = new Set()
  const groups = []
  for (const family of FAMILY_ORDER) {
    const items = TEMPLATES.filter(t => t.family === family)
    items.forEach(t => seen.add(t.id))
    if (items.length) groups.push({ family, items })
  }
  // Anything with a family not listed above still gets shown rather than silently dropped.
  const rest = TEMPLATES.filter(t => !seen.has(t.id))
  if (rest.length) groups.push({ family: 'pattern', items: rest })
  return groups
}

// Slot map rendered as a human-readable line under each card, so a judge can see exactly
// what the one-tap run is asking for before they tap it.
export function describeSlots(slots, fallback) {
  const entries = Object.entries(slots || {})
  if (!entries.length) return fallback
  return entries.map(([k, v]) => `${k}: ${String(v).replace(/_/g, ' ')}`).join(' · ')
}
