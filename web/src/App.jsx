import React, { Suspense, useEffect, useRef, useState } from 'react'
import { api } from './api'
import { MapView, TrendChart, NetworkGraph, BarChart, prefetchViz } from './viz'
import { TEMPLATES, TEMPLATE_COUNT, FAMILY_LABELS, groupedTemplates, describeSlots, localize }
  from './catalog'

// Chrome labels, bilingual. Kannada chrome strings are MACHINE-DRAFT (short common words;
// flagged for native review before submission — content answers come from the backend).
const L = {
  en: {
    sub: 'KSP Crime Intelligence · Team Aurora',
    ask: 'Ask', askTab: 'Ask (NL)', copilotTab: 'Chargesheet Co-pilot', auditTab: 'Audit Trail',
    askTabS: 'Ask', copilotTabS: 'Co-pilot', auditTabS: 'Audit',
    stageLabel: 'Stage', vizLoading: 'Loading visualization…',
    vizFailed: 'Visualization could not load.',
    vizFailedSub: 'The chart library did not download. The verified answer and its provenance are unaffected.',
    overviewTab: 'Overview', overviewTabS: 'Overview',
    browseTab: `Browse all ${TEMPLATE_COUNT}`, browseTabS: 'Browse',
    overviewTitle: 'State snapshot — live, no question needed',
    overviewSub: 'Four standing answers, computed on load. Tap any panel to put it on the stage.',
    browseTitle: `Everything this system can answer — all ${TEMPLATE_COUNT}`,
    browseSub: 'The model never writes a query; it only picks one of these verified templates. Running one from here skips the model entirely.',
    run: 'Run', running: 'Running', backToCatalogue: 'All questions',
    showOnStage: 'Show on stage', onStage: 'On stage',
    gated: 'Human-confirmation gate', needsInput: 'Needs an input',
    guarded: 'Fairness Guard', panelsLoading: 'Computing state snapshot…',
    panelFailed: 'Unavailable right now.',
    allScope: 'statewide · all categories · all time',
    cached: 'CACHED',
    errorLabel: 'Error',
    errorHint: 'The analytics service is unreachable. Frozen answers are served where available.',
    copilotNote: 'Decision-support: verify identity and sections before filing.',
    priorFirs: 'prior FIRs', totalLabel: 'total',
    deadlineLabel: 'deadline', dayUnit: 'day', registeredLabel: 'registered', filedLabel: 'filed',
    methodLabel: 'method', routerLabel: 'router',
    thTitle: 'Title',
    thSeq: '#', thTime: 'time', thUser: 'user', thQuestion: 'question',
    thTemplate: 'template', thConf: 'conf', thFairness: 'fairness', thHash: 'hash',
    askTitle: 'Ask the crime record — English or ಕನ್ನಡ',
    placeholder: 'e.g. show chain snatching hotspots in Mysuru…',
    try: 'Try:', asking: 'Asking', answer: 'Answer', clarify: 'Clarification needed',
    notSupported: 'Not supported', provenance: 'Provenance (Trust Layer)',
    liveFeed: 'LIVE FIR FEED', redzone: 'RED-ZONE ALERTS',
    stageIdle: 'The state is watching.',
    stageIdleSub: 'Ask a question — the map, network and trends light up here.',
    stageSuppressed: 'Suppressed by the Fairness Guard.',
    stageNoViz: 'This answer has no map or chart.',
    stageNoVizSub: 'The verified answer, its query and its provenance are in the dossier.',
    emptyDock: 'Ask a question above, or tap an example. Every answer ships with its exact query, source rows, calibrated confidence and an audit reference.',
    copilotTitle: 'Chargesheet / Case-diary Co-pilot',
    copilotPh: 'Accused name (resolved to a canonical identity)…',
    build: 'Build packet', building: 'Building',
    accusedCase: 'Accused & current case', priorRecord: 'Prior record',
    coAccused: 'Co-accused network', clockTitle: 'BNSS limitation clock',
    suggested: 'Suggested sections (IPC → BNS)',
    auditTitle: 'Tamper-evident audit trail (SHA-256 hash chain)',
    chainIntact: 'CHAIN INTACT', tampering: 'TAMPERING DETECTED', entries: 'entries',
    noAudit: 'No audit entries yet — ask a few questions in the Ask tab.',
    refuses: 'The system refuses to guess rather than risk a wrong answer.',
    footer: 'Decision-support, not automated decision-making · spatial output reflects reported crime · synthetic data · every answer is provenance-stamped & audit-logged.',
    schemaLineage: 'derived from the official KSP schema:',
  },
  kn: {
    sub: 'ಕರಾಪೊ ಅಪರಾಧ ಗುಪ್ತಚರ · ಟೀಮ್ ಅರೋರಾ',
    ask: 'ಕೇಳಿ', askTab: 'ಕೇಳಿ (NL)', copilotTab: 'ಚಾರ್ಜ್‌ಶೀಟ್ ಸಹಾಯಕ', auditTab: 'ಆಡಿಟ್ ಜಾಡು',
    askTabS: 'ಕೇಳಿ', copilotTabS: 'ಸಹಾಯಕ', auditTabS: 'ಆಡಿಟ್',
    stageLabel: 'ವೇದಿಕೆ', vizLoading: 'ದೃಶ್ಯ ಲೋಡ್ ಆಗುತ್ತಿದೆ…',
    vizFailed: 'ದೃಶ್ಯ ಲೋಡ್ ಆಗಲಿಲ್ಲ.',
    vizFailedSub: 'ಚಾರ್ಟ್ ಲೈಬ್ರರಿ ಡೌನ್‌ಲೋಡ್ ಆಗಲಿಲ್ಲ. ಪರಿಶೀಲಿತ ಉತ್ತರ ಮತ್ತು ಅದರ ಮೂಲಾಧಾರ ಬದಲಾಗಿಲ್ಲ.',
    overviewTab: 'ಸಾರಾಂಶ', overviewTabS: 'ಸಾರಾಂಶ',
    browseTab: `ಎಲ್ಲಾ ${TEMPLATE_COUNT}`, browseTabS: 'ಪಟ್ಟಿ',
    overviewTitle: 'ರಾಜ್ಯ ಸಾರಾಂಶ — ಪ್ರಶ್ನೆ ಇಲ್ಲದೆ',
    overviewSub: 'ಲೋಡ್ ಆದಾಗಲೇ ಸಿದ್ಧವಾದ ನಾಲ್ಕು ಉತ್ತರಗಳು. ವೇದಿಕೆಯಲ್ಲಿ ತೋರಿಸಲು ಒತ್ತಿ.',
    browseTitle: `ಈ ವ್ಯವಸ್ಥೆ ಉತ್ತರಿಸಬಲ್ಲ ಎಲ್ಲವೂ — ಒಟ್ಟು ${TEMPLATE_COUNT}`,
    browseSub: 'ಮಾದರಿ ಎಂದಿಗೂ ಕ್ವೆರಿ ಬರೆಯುವುದಿಲ್ಲ; ಈ ಪರಿಶೀಲಿತ ಟೆಂಪ್ಲೇಟ್‌ಗಳಲ್ಲಿ ಒಂದನ್ನು ಆರಿಸುತ್ತದೆ ಅಷ್ಟೆ.',
    run: 'ಚಲಾಯಿಸಿ', running: 'ಚಲಾಯಿಸಲಾಗುತ್ತಿದೆ', backToCatalogue: 'ಎಲ್ಲಾ ಪ್ರಶ್ನೆಗಳು',
    showOnStage: 'ವೇದಿಕೆಯಲ್ಲಿ ತೋರಿಸಿ', onStage: 'ವೇದಿಕೆಯಲ್ಲಿ',
    gated: 'ಮಾನವ ದೃಢೀಕರಣ ಅಗತ್ಯ', needsInput: 'ಇನ್‌ಪುಟ್ ಬೇಕು',
    guarded: 'ನ್ಯಾಯ ಕಾವಲು', panelsLoading: 'ರಾಜ್ಯ ಸಾರಾಂಶ ಸಿದ್ಧವಾಗುತ್ತಿದೆ…',
    panelFailed: 'ಸದ್ಯಕ್ಕೆ ಲಭ್ಯವಿಲ್ಲ.',
    allScope: 'ರಾಜ್ಯಾದ್ಯಂತ · ಎಲ್ಲಾ ವರ್ಗ · ಎಲ್ಲಾ ಕಾಲ',
    cached: 'ಸಂಗ್ರಹಿತ',
    errorLabel: 'ದೋಷ',
    errorHint: 'ವಿಶ್ಲೇಷಣಾ ಸೇವೆ ಲಭ್ಯವಿಲ್ಲ. ಲಭ್ಯವಿರುವಲ್ಲಿ ಸಂಗ್ರಹಿತ ಉತ್ತರಗಳನ್ನು ನೀಡಲಾಗುತ್ತಿದೆ.',
    copilotNote: 'ನಿರ್ಧಾರ-ಬೆಂಬಲ ಮಾತ್ರ: ಸಲ್ಲಿಸುವ ಮೊದಲು ಗುರುತು ಮತ್ತು ಸೆಕ್ಷನ್‌ಗಳನ್ನು ಪರಿಶೀಲಿಸಿ.',
    priorFirs: 'ಹಿಂದಿನ FIRಗಳು', totalLabel: 'ಒಟ್ಟು',
    deadlineLabel: 'ಕಾಲಮಿತಿ', dayUnit: 'ದಿನ', registeredLabel: 'ದಾಖಲಾದ ದಿನಾಂಕ', filedLabel: 'ಸಲ್ಲಿಸಿದ ದಿನಾಂಕ',
    methodLabel: 'ವಿಧಾನ', routerLabel: 'ರೂಟರ್',
    thTitle: 'ಶೀರ್ಷಿಕೆ',
    thSeq: 'ಕ್ರ.ಸಂ', thTime: 'ಸಮಯ', thUser: 'ಬಳಕೆದಾರ', thQuestion: 'ಪ್ರಶ್ನೆ',
    thTemplate: 'ಟೆಂಪ್ಲೇಟ್', thConf: 'ವಿಶ್ವಾಸ', thFairness: 'ನ್ಯಾಯ', thHash: 'ಹ್ಯಾಶ್',
    askTitle: 'ಅಪರಾಧ ದಾಖಲೆಯನ್ನು ಕೇಳಿ — ಕನ್ನಡ ಅಥವಾ English',
    placeholder: 'ಉದಾ: ಮೈಸೂರಿನಲ್ಲಿ ಚೈನ್ ಸ್ನ್ಯಾಚಿಂಗ್ ಹಾಟ್‌ಸ್ಪಾಟ್‌ಗಳು…',
    try: 'ಪ್ರಯತ್ನಿಸಿ:', asking: 'ಕೇಳಲಾಗುತ್ತಿದೆ', answer: 'ಉತ್ತರ', clarify: 'ಸ್ಪಷ್ಟನೆ ಬೇಕು',
    notSupported: 'ಬೆಂಬಲಿತವಲ್ಲ', provenance: 'ಮೂಲಾಧಾರ (ನಂಬಿಕೆ ಪದರ)',
    liveFeed: 'ನೇರ FIR ಫೀಡ್', redzone: 'ರೆಡ್-ಝೋನ್ ಎಚ್ಚರಿಕೆಗಳು',
    stageIdle: 'ರಾಜ್ಯ ವೀಕ್ಷಣೆಯಲ್ಲಿದೆ.',
    stageIdleSub: 'ಪ್ರಶ್ನೆ ಕೇಳಿ — ನಕ್ಷೆ, ಜಾಲ ಮತ್ತು ಪ್ರವೃತ್ತಿಗಳು ಇಲ್ಲಿ ಬೆಳಗುತ್ತವೆ.',
    stageSuppressed: 'ನ್ಯಾಯ ಕಾವಲು ಇದನ್ನು ತಡೆದಿದೆ.',
    stageNoViz: 'ಈ ಉತ್ತರಕ್ಕೆ ನಕ್ಷೆ ಅಥವಾ ಚಾರ್ಟ್ ಇಲ್ಲ.',
    stageNoVizSub: 'ಪರಿಶೀಲಿತ ಉತ್ತರ, ಅದರ ಕ್ವೆರಿ ಮತ್ತು ಮೂಲಾಧಾರ ದಾಖಲೆಯಲ್ಲಿವೆ.',
    emptyDock: 'ಮೇಲೆ ಪ್ರಶ್ನೆ ಕೇಳಿ ಅಥವಾ ಉದಾಹರಣೆ ಒತ್ತಿ. ಪ್ರತಿ ಉತ್ತರದೊಂದಿಗೆ ಅದರ ಕ್ವೆರಿ, ಮೂಲ ಸಾಲುಗಳು, ವಿಶ್ವಾಸ ಮತ್ತು ಆಡಿಟ್ ಉಲ್ಲೇಖ ಬರುತ್ತದೆ.',
    copilotTitle: 'ಚಾರ್ಜ್‌ಶೀಟ್ / ಕೇಸ್-ಡೈರಿ ಸಹಾಯಕ',
    copilotPh: 'ಆರೋಪಿಯ ಹೆಸರು…',
    build: 'ಪ್ಯಾಕೆಟ್ ರಚಿಸಿ', building: 'ರಚಿಸಲಾಗುತ್ತಿದೆ',
    accusedCase: 'ಆರೋಪಿ ಮತ್ತು ಪ್ರಸ್ತುತ ಪ್ರಕರಣ', priorRecord: 'ಹಿಂದಿನ ದಾಖಲೆ',
    coAccused: 'ಸಹ-ಆರೋಪಿ ಜಾಲ', clockTitle: 'BNSS ಕಾಲಮಿತಿ ಗಡಿಯಾರ',
    suggested: 'ಸೂಚಿತ ಸೆಕ್ಷನ್‌ಗಳು (IPC → BNS)',
    auditTitle: 'ತಿದ್ದಲಾಗದ ಆಡಿಟ್ ಜಾಡು (SHA-256 ಸರಪಳಿ)',
    chainIntact: 'ಸರಪಳಿ ಭದ್ರ', tampering: 'ತಿದ್ದುಪಡಿ ಪತ್ತೆ', entries: 'ದಾಖಲೆಗಳು',
    noAudit: 'ಇನ್ನೂ ಆಡಿಟ್ ದಾಖಲೆಗಳಿಲ್ಲ — ಕೆಲವು ಪ್ರಶ್ನೆಗಳನ್ನು ಕೇಳಿ.',
    refuses: 'ತಪ್ಪು ಉತ್ತರದ ಬದಲು ಸ್ಪಷ್ಟನೆ ಕೇಳುವುದು ಈ ವ್ಯವಸ್ಥೆಯ ನಿಯಮ.',
    footer: 'ನಿರ್ಧಾರ-ಬೆಂಬಲ ಮಾತ್ರ · ವರದಿಯಾದ ಅಪರಾಧ ಮಾತ್ರ · ಸಿಂಥೆಟಿಕ್ ಡೇಟಾ · ಪ್ರತಿ ಉತ್ತರ ಆಡಿಟ್-ಲಾಗ್ ಆಗಿದೆ.',
    schemaLineage: 'ಅಧಿಕೃತ KSP ಸ್ಕೀಮಾದಿಂದ:',
  },
}

const EXAMPLES = [
  'show chain snatching hotspots in Mysuru last quarter',
  'chargesheet rate by district',
  'show the network around TID002251',
  'show me FIR 104010010202500001',
  'trend of cybercrime in Bengaluru over the last year',
  'caste breakdown of NDPS accused in Kalaburagi',
  // Was a Kannada question, which was the ONLY English-mode chip with no demo_cache entry:
  // offline it hard-failed instead of answering. Kannada mode now has its own chips, so the
  // bilingual affordance is not lost. This replacement is cache-backed AND draws a chart.
  'which stations are overloaded in Bengaluru',
  'what is the BNS equivalent of IPC 420',
]

// The English chips above are pinned to these EXACT strings on purpose: they are the keys of
// the frozen demo_cache `ask` block, so rewording one silently breaks the offline fallback on
// the primary demo path. Kannada chips come from the router's own templates.json examples, so
// a Kannada speaker is offered Kannada questions instead of English ones to translate first.
const EXAMPLES_KN = TEMPLATES.map(t => (t.examples.kn || [])[0]).filter(Boolean).slice(0, 8)
function examplesFor(lang) {
  return lang === 'kn' && EXAMPLES_KN.length ? EXAMPLES_KN : EXAMPLES
}

// The views render "Error: {err}", so String(e) on an Error produced "Error: Error: /execute -> 404"
// in front of a judge. Take the message only.
function errText(e) {
  return (e && e.message) ? e.message : String(e)
}

// The EN/ಕನ್ನಡ toggle is client-side with no re-fetch (and often replays a frozen cache), so every
// answer ships BOTH languages: trust.wrap bakes answer_kn / caveats_kn / confidence_reasons_kn
// alongside the English fields. Pick the active language, falling back to English if a Kannada
// string is missing (e.g. an older cache frozen before this shipped).
function pickAnswer(ans, lang) {
  return (lang === 'kn' && ans && ans.answer_kn) ? ans.answer_kn : (ans && ans.answer)
}
function pickList(ans, key, lang) {
  if (!ans) return []
  const kn = ans[key + '_kn']
  return (lang === 'kn' && kn && kn.length) ? kn : (ans[key] || [])
}

function dotClass(health) {
  const status = (health && health.status) || 'connecting'
  // Answers replayed from the frozen cache must not show a live green light. The product's
  // whole claim is that it never gives a silent wrong answer, and "this is recorded, not
  // live" is exactly the kind of thing that has to be visible rather than inferred.
  if (health && (health._cached || health.router === 'demo-cache')) return 'cached'
  if (status === 'ready' || status === 'ok' || status === 'demo') return 'ready'
  if (status === 'warming') return 'warming'
  if (status === 'error') return 'error'
  return 'offline'
}

// Decide what the dark stage shows for a given trust-wrapped answer.
function stageFor(ans) {
  if (!ans || !ans.supported || ans.needs_disambiguation || ans.suppressed) return null
  const t = ans.template_id, p = ans.payload || {}
  if (t === 'hotspot_by_area_time') return { kind: 'map', cells: p.grid_cells || [], clusters: p.clusters || [] }
  if (t === 'co_offender_network' && p.nodes) return { kind: 'network', data: p }
  if (t === 'co_offender_network' && p.key_players) return { kind: 'bars',
    items: p.key_players.slice(0, 10).map(k => ({ outcome: k.id, n: k.weighted_degree })) }
  if (t === 'crime_trend_over_time') return { kind: 'trend', series: p.series || [] }
  if (t === 'disposal_funnel') return { kind: 'bars', items: (p.funnel || []).map(f => ({ outcome: f.outcome, n: f.n })) }
  if (t === 'station_resource_load') return { kind: 'bars', items: (p.stations || []).slice(0, 10).map(s => ({ outcome: s.station, n: s.cases_per_officer })) }
  if (t === 'io_workload') return { kind: 'bars', items: (p.officers || []).slice(0, 10).map(o => ({ outcome: `${o.io_name} · ${o.station}`, n: o.chargesheets_filed })) }
  if (t === 'victim_offender_demographics' && p.buckets) return { kind: 'bars', items: p.buckets.map(b => ({ outcome: String(b.bucket), n: b.n })) }
  if (t === 'fir_lookup' && p.case && p.case.latitude) {
    // Carry a label so clicking the pin names the case instead of reporting "100% of 1".
    const c = p.case
    return { kind: 'map', clusters: [], cells: [{
      lat: c.latitude, lng: c.longitude, count: 1,
      label: [c.fir_id, c.category, c.station].filter(Boolean).join(' · '),
    }] }
  }
  return null
}

// WHY the stage has nothing to draw. Returning null everywhere made a legitimate outcome look
// like a dead app: three of the eight example chips produce no visualization (a suppressed
// answer, a statute lookup, a plain count), so clicking them emptied the whole dark stage even
// though the dossier had updated. The suppressed case is the worst of the three to hide - the
// Fairness Guard refusing to answer is a feature, not a blank screen.
function stageReason(ans, t) {
  if (!ans) return null
  if (ans.suppressed) return t.stageSuppressed
  if (ans.needs_disambiguation) return t.clarify
  if (!ans.supported) return t.notSupported
  return t.stageNoViz
}

export default function App() {
  const [lang, setLang] = useState('en')
  const t = L[lang]
  const [tab, setTab] = useState('overview')
  const [health, setHealth] = useState(null)
  const [feed, setFeed] = useState([])
  const [alerts, setAlerts] = useState([])
  const [stage, setStage] = useState(null)
  const [stageNote, setStageNote] = useState(null)
  // Every answer path goes through here so "no visualization" always explains itself.
  const showAnswer = a => {
    const s = stageFor(a)
    setStage(s)
    setStageNote(s ? null : stageReason(a, t))
  }

  useEffect(() => {
    const check = () => api.health().then(setHealth).catch(() => setHealth({ status: 'offline' }))
    check()
    // poll: AppSail cold-starts report "warming" for minutes before "ready"
    const id = setInterval(check, 30_000)
    api.feed().then(d => setFeed(d.feed || [])).catch(() => {})
    api.alerts().then(d => setAlerts((d.alerts || []).slice(0, 6))).catch(() => {})
    // Viz libraries are code-split out of the first paint; warm them while the user reads.
    prefetchViz()
    // The stage must never open empty. Statewide hotspots need no question and no slots,
    // so the console can show real work the moment it loads. The functional setState means
    // a user question that lands first is never clobbered by this slower boot call.
    api.execute('hotspot_by_area_time', {})
      .then(a => setStage(prev => prev || stageFor(a)))
      .catch(() => {})
    return () => clearInterval(id)
  }, [])
  const status = health?.status || 'connecting'

  return (
    <div className="app">
      <header className="appbar">
        <div className="brand">
          <div className="brand-mark">⚖️</div>
          <div className="brand-text">
            <span className="brand-title">Pratibimba Nyaya · <span className="brand-kn">ಪ್ರತಿಬಿಂಬ ನ್ಯಾಯ</span></span>
            <span className="brand-sub">{t.sub}</span>
          </div>
        </div>
        <div className="lang-toggle" role="group" aria-label="language">
          <button className={lang === 'en' ? 'active' : ''} onClick={() => setLang('en')}>EN</button>
          <button className={lang === 'kn' ? 'active' : ''} onClick={() => setLang('kn')}>ಕನ್ನಡ</button>
        </div>
        <button
          className={'demo-toggle' + (api.isDemo() ? ' on' : '')}
          disabled={api.demoLocked()}
          title={api.demoLocked()
            ? 'Demo mode pinned on at build (VITE_DEMO=1)'
            : 'Offline demo mode: replay the frozen cache and never call the backend, so Catalyst stays scaled to zero. Turn OFF for the live run.'}
          onClick={() => { api.setDemo(!api.isDemo()); location.reload() }}>
          {api.isDemo() ? '● DEMO' : '○ LIVE'}
        </button>
        <div className="status" title={health ? `router: ${health.router || '—'}` : 'connecting'}>
          <span className={'status-dot ' + dotClass(health)} />
          {health ? <>{health.router ? `${health.router} · ` : ''}{status}</> : 'connecting…'}
        </div>
      </header>

      <div className="layout">
        <Stage t={t} feed={feed} alerts={alerts} stage={stage} note={stageNote} />
        <div className="dock">
          <div className="dock-tabs" role="tablist">
            {[['overview', t.overviewTab, t.overviewTabS], ['ask', t.askTab, t.askTabS],
              ['browse', t.browseTab, t.browseTabS], ['copilot', t.copilotTab, t.copilotTabS],
              ['audit', t.auditTab, t.auditTabS]].map(([k, label, short]) => (
              <button key={k} className={'dock-tab' + (tab === k ? ' active' : '')}
                role="tab" aria-selected={tab === k} title={label}
                onClick={() => setTab(k)}>
                {/* Full labels overflow a 360 px phone; CSS swaps in the short form there. */}
                <span className="tab-full">{label}</span>
                <span className="tab-short">{short}</span>
              </button>
            ))}
          </div>
          <div className="dock-scroll">
            {tab === 'overview' && <OverviewView t={t} lang={lang} onAnswer={showAnswer} />}
            {tab === 'ask' && <AskView t={t} lang={lang} onAnswer={showAnswer} />}
            {tab === 'browse' && <BrowseView t={t} lang={lang} onAnswer={showAnswer} />}
            {tab === 'copilot' && <CopilotView t={t} />}
            {tab === 'audit' && <AuditView t={t} />}
          </div>
        </div>
      </div>

      <footer className="app-footer">{t.footer}</footer>
    </div>
  )
}

/* ============================ THE DARK STAGE ============================ */

// Code-splitting the viz libraries moved them from the initial bundle to runtime chunk
// fetches, which introduced a failure mode that did not exist before: if a chunk cannot be
// downloaded (venue wifi - precisely the scenario DEMO MODE exists for), the rejected import
// throws past Suspense and React unmounts the entire console to a blank white page.
// This boundary contains that to the stage. React.lazy caches the rejected promise, so a
// retry cannot succeed in the same session; the honest move is to say so rather than to
// offer a button that silently does nothing.
class VizBoundary extends React.Component {
  constructor(props) { super(props); this.state = { failed: false } }
  static getDerivedStateFromError() { return { failed: true } }
  componentDidCatch(err) { console.warn('[viz] chunk failed to load:', err && err.message) }
  render() { return this.state.failed ? this.props.fallback : this.props.children }
}

// Readable belt speed, in pixels per second. A fixed 45s loop made the ticker run at
// ~370 px/s with a full feed (the duration was constant while the track length was not),
// which is a blur, not a feed. Duration is now derived so the SPEED is what stays fixed.
const TICKER_PX_PER_SEC = 60

function Stage({ t, feed, alerts, stage, note }) {
  const trackRef = useRef(null)
  const [tickerSecs, setTickerSecs] = useState(null)

  useEffect(() => {
    const el = trackRef.current
    if (!el || feed.length === 0) return
    // The track renders the feed twice and translates exactly one copy (-50%),
    // so the distance travelled per loop is half its scroll width.
    const measure = () => {
      const half = el.scrollWidth / 2
      if (half > 0) setTickerSecs(Math.max(30, Math.round(half / TICKER_PX_PER_SEC)))
    }
    measure()
    // Re-measure across breakpoints: the phone styles shrink the font, so the track
    // shortens and a duration measured at desktop width would run slow there.
    if (typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [feed])

  return (
    // has-viz drives the mobile layout: an EMPTY stage used to eat ~62vh above the fold,
    // so on a phone the visitor met a black void and had to scroll to reach the ask bar.
    <section className={'stage' + (stage ? ' has-viz' : note ? ' has-note' : '')}
      aria-label="intelligence stage">
      {feed.length > 0 && (
        <div className="ticker" aria-hidden="true">
          <span className="ticker-label">{t.liveFeed}</span>
          {/* The mask clips the belt before it reaches the label. Without it the moving
              items slide straight over "LIVE FIR FEED" and the two render on top of
              each other. */}
          <div className="ticker-mask">
          <div className="ticker-track" ref={trackRef}
            style={tickerSecs ? { animationDuration: `${tickerSecs}s` } : undefined}>
            {[...feed, ...feed].map((f, i) => (
              <span className="ticker-item" key={i}>
                <span className="t-id">{(f.registered_ts || '').slice(0, 10)}</span>{' '}
                <span className="t-cat">{f.category}</span> · {f.station}, {f.district}{' '}
                <span className="t-id">#{f.fir_id}</span>
              </span>
            ))}
          </div>
          </div>
        </div>
      )}
      <div className="stage-body">
        {!stage && (
          <div className="stage-empty">
            <div>
              <div className="big">{note || t.stageIdle}</div>
              <div>{note ? t.stageNoVizSub : t.stageIdleSub}</div>
            </div>
          </div>
        )}
        {stage && (
          <VizBoundary fallback={<div className="stage-empty"><div>
            <div className="big">{t.vizFailed}</div>
            <div>{t.vizFailedSub}</div></div></div>}>
            <Suspense fallback={<div className="stage-empty"><div>
              <span className="spinner" /> {t.vizLoading}</div></div>}>
              {stage.kind === 'map' && <MapView cells={stage.cells} clusters={stage.clusters} />}
              {stage.kind === 'network' && <NetworkGraph data={stage.data} />}
              {stage.kind === 'trend' && <TrendChart series={stage.series} />}
              {stage.kind === 'bars' && <BarChart items={stage.items} />}
            </Suspense>
          </VizBoundary>
        )}
      </div>
      <div className="stage-foot">
        <span className="ticker-label">{t.redzone}</span>
        {alerts.length === 0 && <span>—</span>}
        {alerts.map((a, i) => (
          <span className="alert-chip" key={i}>
            <span className={'dot ' + (a.severity === 'red' ? 'red' : 'amber')} />
            d{a.district_id} · c{a.category_id} · z={a.z_score}
          </span>
        ))}
      </div>
    </section>
  )
}

/* ============================ ASK + DOSSIER ============================ */

function AskView({ t, lang, onAnswer }) {
  const examples = examplesFor(lang)
  const [q, setQ] = useState(examples[0])
  const [ans, setAns] = useState(null)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState(null)
  // The chips stay enabled while a question is in flight, so a second click can land before
  // the first resolves. Without a sequence guard the SLOWER response wins and the dossier
  // ends up showing the answer to a question the user already moved on from.
  const seq = useRef(0)
  async function run(question) {
    const mine = ++seq.current
    setLoading(true); setErr(null)
    try {
      const a = await api.ask(question)
      if (mine !== seq.current) return              // superseded; drop it silently
      setAns(a); onAnswer(a)
    } catch (e) {
      if (mine === seq.current) setErr(errText(e))
    } finally {
      if (mine === seq.current) setLoading(false)
    }
  }
  return (
    <>
      <div className="card">
        <div className="section-title">{t.askTitle}</div>
        <div className="querybar">
          <input value={q} onChange={e => setQ(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && run(q)} placeholder={t.placeholder} />
          <button className="btn" onClick={() => run(q)} disabled={loading}>
            {loading ? <><span className="spinner" /> {t.asking}</> : t.ask}</button>
        </div>
        <div className="chips">
          <span className="chips-label">{t.try}</span>
          {examples.map(x => <span key={x} className="chip" onClick={() => { setQ(x); run(x) }}>{x}</span>)}
        </div>
      </div>
      {/* The old hint told a police officer to run `cd services/analytics && python3 api.py`,
          which is a developer instruction leaking into a judge-facing surface. */}
      {err && <div className="card" style={{ color: 'var(--bad)' }}>{t.errorLabel}: {err}
        <div className="muted" style={{ marginTop: 4 }}>{t.errorHint}</div></div>}
      {!ans && !err && !loading && <div className="card"><div className="empty">{t.emptyDock}</div></div>}
      {ans && <AnswerDossier t={t} lang={lang} ans={ans} />}
    </>
  )
}

function AnswerDossier({ t, ans, lang }) {
  if (ans.needs_disambiguation)
    return <div className="card"><div className="section-title">{t.clarify}</div>
      <div className="answer">{ans.disambiguation_question || 'Please clarify your question.'}</div>
      <div className="kv">{t.refuses}</div></div>
  if (!ans.supported)
    return <div className="card"><div className="answer">{t.notSupported}</div>
      <div className="kv">{ans.message}</div></div>
  const p = ans.provenance || {}
  return (
    <div className="card">
      <VerificationStrip t={t} ans={ans} />
      <div className="answer">{pickAnswer(ans, lang)}</div>
      {pickList(ans, 'confidence_reasons', lang).map((r, i) => <div key={i} className="kv">• {r}</div>)}
      {pickList(ans, 'caveats', lang).map((c, i) => <div key={i} className="caveat">⚠ {c}</div>)}
      {ans.fairness && ans.fairness.action !== 'none' && pickList(ans.fairness, 'reasons', lang).map((r, i) =>
        <div key={i} className="caveat fair">🛡 {r}</div>)}
      <div className="section-title" style={{ marginTop: 14 }}>{t.provenance}</div>
      <div className="kv">{t.methodLabel}: {p.method} · n = {p.n}</div>
      {p.query && <div className="mono">{p.query}</div>}
      {p.sample_rows && p.sample_rows.length > 0 && <RowsTable rows={p.sample_rows} />}
    </div>
  )
}

// The brand element: every answer opens with its verification strip.
function VerificationStrip({ t, ans }) {
  const band = ans.confidence_band || 'low'
  const conf = Math.round((ans.confidence || 0) * 100)
  const p = ans.provenance || {}
  return (
    <div className="vstrip">
      <span className="v-template">{ans.template_id}</span>
      <span className="v-sep">|</span>
      <span>n={p.n ?? '—'}</span>
      <span className="v-sep">|</span>
      <span className="vconf">
        <span className="vconf-bar"><span className={'vconf-fill ' + band}
          style={{ width: `${Math.max(conf, 4)}%` }} /></span>
        <span className={'band ' + band}>{band.toUpperCase()} {conf}%</span>
      </span>
      {ans.router_confidence != null && <>
        <span className="v-sep">|</span><span>{t.routerLabel} {Math.round(ans.router_confidence * 100)}%</span></>}
      {/* Replayed from the frozen cache, not computed just now. Sits in the verification
          strip because that is where every other honesty signal for this answer lives. */}
      {ans._cached && <span className="tag cache">{t.cached}</span>}
      {ans.audit_ref && <span className="v-audit">🔗 {ans.audit_ref}</span>}
      {p.lineage && p.lineage.length > 0 &&
        <span className="v-lineage">{t.schemaLineage} {p.lineage.join(' · ')}</span>}
    </div>
  )
}

function RowsTable({ rows }) {
  if (!rows.length || typeof rows[0] !== 'object') return null
  const cols = Object.keys(rows[0]).slice(0, 5)
  // A 5-column table of 40-char cells cannot fit a phone: scroll it inside its own
  // box instead of letting it widen the page.
  return (
    <div className="table-wrap" style={{ marginTop: 10 }}>
      <table>
        <thead><tr>{cols.map(c => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>{rows.slice(0, 5).map((r, i) => <tr key={i}>{cols.map(c =>
          <td key={c}>{String(r[c]).slice(0, 40)}</td>)}</tr>)}</tbody>
      </table>
    </div>
  )
}

/* ============================ OVERVIEW (the standing dashboard) ============================ */

// Four standing answers the console produces without being asked. Each runs through
// /execute, so no model is involved, and the frozen demo cache covers all four offline.
// This is what stops the console opening as a blank canvas that only rewards a visitor
// who already knows what to type.
const OVERVIEW_PANELS = [
  { id: 'emerging_trend_alert', slots: {} },
  { id: 'disposal_funnel', slots: {} },
  { id: 'crime_trend_over_time', slots: { period: 'last_year' } },
  { id: 'station_resource_load', slots: {} },
]

// Panels are answers to standing questions, not live telemetry, so a tab's worth of reuse
// costs nothing and saves the analytics container four heavy queries per revisit.
const PANEL_CACHE_KEY = 'pn.overview.v1'
const PANEL_TTL_MS = 10 * 60 * 1000
function readPanelCache() {
  try {
    const o = JSON.parse(sessionStorage.getItem(PANEL_CACHE_KEY) || 'null')
    return o && typeof o.at === 'number' && Date.now() - o.at < PANEL_TTL_MS ? o.rows : null
  } catch { return null }
}
function writePanelCache(rows) {
  try { sessionStorage.setItem(PANEL_CACHE_KEY, JSON.stringify({ at: Date.now(), rows })) } catch { /* private mode */ }
}

function OverviewView({ t, lang, onAnswer }) {
  const [panels, setPanels] = useState(() => readPanelCache())
  const [done, setDone] = useState(() => readPanelCache() != null)

  useEffect(() => {
    if (done) return
    let live = true
    // Sequential on purpose. api.execute also queues globally, but running the loop serially
    // lets each panel render the moment it lands instead of the grid appearing all at once
    // after the slowest one.
    ;(async () => {
      const rows = []
      for (const p of OVERVIEW_PANELS) {
        let ans = null
        try { ans = await api.execute(p.id, p.slots) } catch { ans = null }
        if (!live) return
        rows.push({ ...p, ans })
        setPanels([...rows])
      }
      if (!live) return
      setDone(true)
      if (rows.some(r => r.ans)) writePanelCache(rows)
    })()
    return () => { live = false }
  }, [])

  const nameOf = id => {
    const tpl = TEMPLATES.find(x => x.id === id)
    return tpl ? localize(tpl, lang).name : id
  }
  const pending = OVERVIEW_PANELS.length - ((panels && panels.length) || 0)
  return (
    <>
      <div className="card">
        <div className="section-title">{t.overviewTitle}</div>
        <div className="kv">{t.overviewSub}</div>
      </div>
      {panels && panels.length > 0 && (
        <div className="panel-grid">
          {panels.map(p => (
            <PanelCard key={p.id} t={t} lang={lang} title={nameOf(p.id)} ans={p.ans}
              onClick={() => p.ans && onAnswer(p.ans)} />
          ))}
        </div>
      )}
      {pending > 0 && <div className="card"><div className="empty">
        <span className="spinner" /> {t.panelsLoading}</div></div>}
    </>
  )
}

// Spans, not divs: a <button> may only contain phrasing content, and CSS makes them block.
// Keeping the real <button> keeps keyboard activation and focus rings for free.
function PanelCard({ t, lang, title, ans, onClick }) {
  const ok = ans && ans.supported && !ans.needs_disambiguation
  const band = (ans && ans.confidence_band) || 'low'
  const conf = Math.round(((ans && ans.confidence) || 0) * 100)
  const canStage = !!(ok && stageFor(ans))
  return (
    <button type="button" className={'panel' + (canStage ? ' clickable' : '')}
      onClick={canStage ? onClick : undefined} disabled={!canStage}>
      <span className="panel-title">{title}</span>
      {ok ? <>
        <span className="panel-answer">{pickAnswer(ans, lang)}</span>
        <span className="panel-foot">
          <span className={'band ' + band}>{band.toUpperCase()} {conf}%</span>
          {ans.provenance && ans.provenance.n != null && <span className="kv">n = {ans.provenance.n}</span>}
          {ans._cached && <span className="tag cache">{t.cached}</span>}
          {canStage && <span className="panel-cta">{t.showOnStage} →</span>}
        </span>
      </> : <span className="muted">{t.panelFailed}</span>}
    </button>
  )
}

/* ==================== BROWSE (the whole capability surface, visible) ==================== */

function BrowseView({ t, lang, onAnswer }) {
  const [ans, setAns] = useState(null)
  const [ranId, setRanId] = useState(null)
  const [busy, setBusy] = useState(null)
  const [err, setErr] = useState(null)
  const [inputs, setInputs] = useState({})

  async function run(tpl) {
    const slots = { ...tpl.slots }
    if (tpl.needsInput) {
      const v = (inputs[tpl.id] || '').trim()
      if (!v) return                       // gated templates never run on an empty input
      slots[tpl.needsInput.slot] = v
    }
    setBusy(tpl.id); setErr(null)
    try {
      const a = await api.execute(tpl.id, slots)
      setAns(a); setRanId(tpl.id); onAnswer(a)
    } catch (e) { setErr(errText(e)) } finally { setBusy(null) }
  }

  if (ans) {
    const found = TEMPLATES.find(x => x.id === ranId)
    const ran = found && localize(found, lang)
    return (
      <>
        <div className="card browse-back">
          <button className="linkbtn" onClick={() => { setAns(null); setRanId(null) }}>
            ◂ {t.backToCatalogue}</button>
          <span className="kv">{ran ? ran.name : ranId}</span>
        </div>
        <AnswerDossier t={t} lang={lang} ans={ans} />
      </>
    )
  }

  return (
    <>
      <div className="card">
        <div className="section-title">{t.browseTitle}</div>
        <div className="kv">{t.browseSub}</div>
      </div>
      {err && <div className="card" style={{ color: 'var(--bad)' }}>{t.errorLabel}: {err}</div>}
      {groupedTemplates().map(g => (
        <div className="card" key={g.family}>
          <div className="section-title">{(FAMILY_LABELS[lang] || FAMILY_LABELS.en)[g.family] || g.family}</div>
          <div className="tpl-list">
            {g.items.map(raw => {
              // Name and description are localized; the template id below stays verbatim
              // because it is an identifier the verification strip must match exactly.
              const tpl = localize(raw, lang)
              return (
              <div className="tpl" key={tpl.id}>
                <div className="tpl-head">
                  <span className="tpl-name">{tpl.name}</span>
                  {tpl.fairnessFlag && <span className="tag guard">🛡 {t.guarded}</span>}
                  {tpl.needsInput && <span className="tag gate">
                    {tpl.id === 'repeat_offender_profile' ? t.gated : t.needsInput}</span>}
                </div>
                <div className="tpl-desc">{tpl.description}</div>
                <div className="tpl-run">
                  {tpl.needsInput
                    ? <input value={inputs[tpl.id] || ''} placeholder={tpl.needsInput.example}
                        aria-label={tpl.needsInput.slot}
                        onChange={e => setInputs({ ...inputs, [tpl.id]: e.target.value })}
                        onKeyDown={e => e.key === 'Enter' && run(tpl)} />
                    : <span className="tpl-slots">{describeSlots(tpl.slots, t.allScope)}</span>}
                  <button className="btn btn-sm" onClick={() => run(tpl)} disabled={busy === tpl.id}>
                    {busy === tpl.id ? <><span className="spinner" /> {t.running}</> : t.run}</button>
                </div>
                <code className="tpl-id">{tpl.id}</code>
              </div>
              )
            })}
          </div>
        </div>
      ))}
    </>
  )
}

/* ============================ CO-PILOT ============================ */

function CopilotView({ t }) {
  const [name, setName] = useState('')
  const [cp, setCp] = useState(null)
  const [err, setErr] = useState(null)
  const [loading, setLoading] = useState(false)
  async function run() {
    setErr(null); setCp(null); setLoading(true)
    try { setCp(await api.copilot(name)) } catch (e) { setErr(errText(e)) } finally { setLoading(false) }
  }
  return (
    <>
      <div className="card">
        <div className="section-title">{t.copilotTitle}</div>
        <div className="querybar">
          <input value={name} onChange={e => setName(e.target.value)} onKeyDown={e => e.key === 'Enter' && run()}
            placeholder={t.copilotPh} />
          <button className="btn" onClick={run} disabled={loading}>
            {loading ? <><span className="spinner" /> {t.building}</> : t.build}</button>
        </div>
        <div className="kv" style={{ marginTop: 8 }}>{t.copilotNote}</div>
      </div>
      {err && <div className="card" style={{ color: 'var(--bad)' }}>{t.errorLabel}: {err}</div>}
      {cp && cp.found === false && <div className="card"><div className="empty">{cp.message}</div></div>}
      {cp && cp.found && <CopilotPacket t={t} cp={cp} />}
    </>
  )
}

function CopilotPacket({ t, cp }) {
  const cl = cp.limitation_clock || {}
  const filed = !!cl.filed_on
  const klass = filed
    ? (cl.status && cl.status.startsWith('FILED LATE') ? 'late' : 'filed')
    : (cl.status === 'OVERDUE' ? 'OVERDUE' : cl.status === 'on track' ? 'on' : 'due')
  return (
    <>
      <div className="card">
        <div className="section-title">{t.accusedCase}</div>
        <div className="answer">{cp.accused}</div>
        <div className="kv">{cp.current_case.fir_id} · {cp.current_case.category} · {cp.current_case.status}</div>
        <div className="kv" style={{ marginTop: 8 }}>{cp.current_case.narrative}</div>
        <div className="section-title" style={{ marginTop: 14 }}>{t.priorRecord}</div>
        <div className="kv">{cp.prior_record.prior_count} {t.priorFirs} ({t.totalLabel} {cp.prior_record.total_firs})</div>
        <div className="section-title" style={{ marginTop: 14 }}>{t.coAccused}</div>
        <div className="chips">{cp.co_accused.slice(0, 8).map((c, i) =>
          <span key={i} className="pill">{c.name} ({c.shared_cases})</span>)}</div>
      </div>
      <div className="card">
        <div className="section-title">{t.clockTitle}</div>
        <div className={'clock ' + klass}>{cl.status} {(!filed && cl.days_remaining != null) && `· ${cl.days_remaining}d`}</div>
        <div className="kv" style={{ marginTop: 4 }}>
          {t.deadlineLabel} {cl.chargesheet_deadline} ({cl.limitation_days}-{t.dayUnit}) · {t.registeredLabel} {cl.registered}
          {filed && <> · {t.filedLabel} {cl.filed_on}</>}
        </div>
        <div className="section-title" style={{ marginTop: 14 }}>{t.suggested}</div>
        <div className="table-wrap">
          <table><thead><tr><th>IPC</th><th>BNS</th><th>{t.thTitle}</th></tr></thead>
            <tbody>{cp.suggested_sections.map((s, i) => <tr key={i}>
              <td>{s.code}</td><td>{s.bns_equivalent || '—'}</td><td>{s.title}</td></tr>)}</tbody></table>
        </div>
        <div className="caveat" style={{ marginTop: 12 }}>⚠ {cp.disclaimer}</div>
      </div>
    </>
  )
}

/* ============================ AUDIT ============================ */

function AuditView({ t }) {
  const [recent, setRecent] = useState([])
  const [verify, setVerify] = useState(null)
  useEffect(() => {
    api.auditRecent(20).then(d => setRecent(d.recent || [])).catch(() => {})
    api.auditVerify().then(setVerify).catch(() => {})
  }, [])
  return (
    <div className="card">
      <div className="section-title">{t.auditTitle}</div>
      {verify && <div className="answer" style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
        <span className={'band ' + (verify.intact ? 'high' : 'low')}>
          {verify.intact ? t.chainIntact : t.tampering}</span>
        <span className="kv">{verify.entries} {t.entries}</span></div>}
      <div className="table-wrap">
        <table className="audit-table"><thead><tr><th>{t.thSeq}</th><th>{t.thTime}</th><th>{t.thUser}</th>
          <th>{t.thQuestion}</th><th>{t.thTemplate}</th>
          <th>{t.thConf}</th><th>{t.thFairness}</th><th>{t.thHash}</th></tr></thead>
          <tbody>{recent.map(r => <tr key={r.seq}>
            <td>{r.seq}</td><td className="muted">{(r.ts || '').slice(11, 19)}</td><td>{r.role}</td>
            <td>{(r.question || '').slice(0, 40)}</td><td>{r.template_id}</td>
            <td>{r.confidence}</td><td>{r.fairness_action}</td>
            <td className="mono" style={{ padding: '6px 8px', background: 'none', border: 0 }}>{(r.row_hash || '').slice(0, 10)}</td></tr>)}</tbody></table>
      </div>
      {!recent.length && <div className="empty">{t.noAudit}</div>}
    </div>
  )
}
