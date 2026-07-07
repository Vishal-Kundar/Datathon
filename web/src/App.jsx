import React, { useEffect, useRef, useState } from 'react'
import { api } from './api'
import { MapView, TrendChart, NetworkGraph, BarChart } from './viz'

// Chrome labels, bilingual. Kannada chrome strings are MACHINE-DRAFT (short common words;
// flagged for native review before submission — content answers come from the backend).
const L = {
  en: {
    sub: 'KSP Crime Intelligence · Team Aurora',
    ask: 'Ask', askTab: 'Ask (NL)', copilotTab: 'Chargesheet Co-pilot', auditTab: 'Audit Trail',
    askTitle: 'Ask the crime record — English or ಕನ್ನಡ',
    placeholder: 'e.g. show chain snatching hotspots in Mysuru…',
    try: 'Try:', asking: 'Asking', answer: 'Answer', clarify: 'Clarification needed',
    notSupported: 'Not supported', provenance: 'Provenance (Trust Layer)',
    liveFeed: 'LIVE FIR FEED', redzone: 'RED-ZONE ALERTS',
    stageIdle: 'The state is watching.',
    stageIdleSub: 'Ask a question — the map, network and trends light up here.',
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
    askTitle: 'ಅಪರಾಧ ದಾಖಲೆಯನ್ನು ಕೇಳಿ — ಕನ್ನಡ ಅಥವಾ English',
    placeholder: 'ಉದಾ: ಮೈಸೂರಿನಲ್ಲಿ ಚೈನ್ ಸ್ನ್ಯಾಚಿಂಗ್ ಹಾಟ್‌ಸ್ಪಾಟ್‌ಗಳು…',
    try: 'ಪ್ರಯತ್ನಿಸಿ:', asking: 'ಕೇಳಲಾಗುತ್ತಿದೆ', answer: 'ಉತ್ತರ', clarify: 'ಸ್ಪಷ್ಟನೆ ಬೇಕು',
    notSupported: 'ಬೆಂಬಲಿತವಲ್ಲ', provenance: 'ಮೂಲಾಧಾರ (ನಂಬಿಕೆ ಪದರ)',
    liveFeed: 'ನೇರ FIR ಫೀಡ್', redzone: 'ರೆಡ್-ಝೋನ್ ಎಚ್ಚರಿಕೆಗಳು',
    stageIdle: 'ರಾಜ್ಯ ವೀಕ್ಷಣೆಯಲ್ಲಿದೆ.',
    stageIdleSub: 'ಪ್ರಶ್ನೆ ಕೇಳಿ — ನಕ್ಷೆ, ಜಾಲ ಮತ್ತು ಪ್ರವೃತ್ತಿಗಳು ಇಲ್ಲಿ ಬೆಳಗುತ್ತವೆ.',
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
  'ಬೆಂಗಳೂರಿನಲ್ಲಿ ಕಳೆದ ತಿಂಗಳು ಎಷ್ಟು ಕಳ್ಳತನಗಳು',
  'what is the BNS equivalent of IPC 420',
]

function dotClass(status) {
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
    return { kind: 'map', cells: [{ lat: p.case.latitude, lng: p.case.longitude, count: 3 }], clusters: [] }
  }
  return null
}

export default function App() {
  const [lang, setLang] = useState('en')
  const t = L[lang]
  const [tab, setTab] = useState('ask')
  const [health, setHealth] = useState(null)
  const [feed, setFeed] = useState([])
  const [alerts, setAlerts] = useState([])
  const [stage, setStage] = useState(null)

  useEffect(() => {
    const check = () => api.health().then(setHealth).catch(() => setHealth({ status: 'offline' }))
    check()
    // poll: AppSail cold-starts report "warming" for minutes before "ready"
    const id = setInterval(check, 30_000)
    api.feed().then(d => setFeed(d.feed || [])).catch(() => {})
    api.alerts().then(d => setAlerts((d.alerts || []).slice(0, 6))).catch(() => {})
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
        <div className="status" title={health ? `router: ${health.router || '—'}` : 'connecting'}>
          <span className={'status-dot ' + dotClass(status)} />
          {health ? <>{health.router ? `${health.router} · ` : ''}{status}</> : 'connecting…'}
        </div>
      </header>

      <div className="layout">
        <Stage t={t} feed={feed} alerts={alerts} stage={stage} />
        <div className="dock">
          <div className="dock-tabs">
            {[['ask', t.askTab], ['copilot', t.copilotTab], ['audit', t.auditTab]].map(([k, label]) => (
              <button key={k} className={'dock-tab' + (tab === k ? ' active' : '')}
                onClick={() => setTab(k)}>{label}</button>
            ))}
          </div>
          <div className="dock-scroll">
            {tab === 'ask' && <AskView t={t} onAnswer={a => setStage(stageFor(a))} />}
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

function Stage({ t, feed, alerts, stage }) {
  return (
    <section className="stage" aria-label="intelligence stage">
      {feed.length > 0 && (
        <div className="ticker" aria-hidden="true">
          <span className="ticker-label">{t.liveFeed}</span>
          <div className="ticker-track">
            {[...feed, ...feed].map((f, i) => (
              <span className="ticker-item" key={i}>
                <span className="t-id">{(f.registered_ts || '').slice(0, 10)}</span>{' '}
                <span className="t-cat">{f.category}</span> · {f.station}, {f.district}{' '}
                <span className="t-id">#{f.fir_id}</span>
              </span>
            ))}
          </div>
        </div>
      )}
      <div className="stage-body">
        {!stage && (
          <div className="stage-empty">
            <div>
              <div className="big">{t.stageIdle}</div>
              <div>{t.stageIdleSub}</div>
            </div>
          </div>
        )}
        {stage?.kind === 'map' && <MapView cells={stage.cells} clusters={stage.clusters} />}
        {stage?.kind === 'network' && <NetworkGraph data={stage.data} />}
        {stage?.kind === 'trend' && <TrendChart series={stage.series} />}
        {stage?.kind === 'bars' && <BarChart items={stage.items} />}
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

function AskView({ t, onAnswer }) {
  const [q, setQ] = useState(EXAMPLES[0])
  const [ans, setAns] = useState(null)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState(null)
  async function run(question) {
    setLoading(true); setErr(null)
    try {
      const a = await api.ask(question)
      setAns(a); onAnswer(a)
    } catch (e) { setErr(String(e)) } finally { setLoading(false) }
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
          {EXAMPLES.map(x => <span key={x} className="chip" onClick={() => { setQ(x); run(x) }}>{x}</span>)}
        </div>
      </div>
      {err && <div className="card" style={{ color: 'var(--bad)' }}>Error: {err}
        <div className="muted" style={{ marginTop: 4 }}>Is the analytics service running? (cd services/analytics && python3 api.py)</div></div>}
      {!ans && !err && !loading && <div className="card"><div className="empty">{t.emptyDock}</div></div>}
      {ans && <AnswerDossier t={t} ans={ans} />}
    </>
  )
}

function AnswerDossier({ t, ans }) {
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
      <div className="answer">{ans.answer}</div>
      {(ans.confidence_reasons || []).map((r, i) => <div key={i} className="kv">• {r}</div>)}
      {(ans.caveats || []).map((c, i) => <div key={i} className="caveat">⚠ {c}</div>)}
      {ans.fairness && ans.fairness.action !== 'none' && (ans.fairness.reasons || []).map((r, i) =>
        <div key={i} className="caveat fair">🛡 {r}</div>)}
      <div className="section-title" style={{ marginTop: 14 }}>{t.provenance}</div>
      <div className="kv">method: {p.method} · n = {p.n}</div>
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
        <span className="v-sep">|</span><span>router {Math.round(ans.router_confidence * 100)}%</span></>}
      {ans.audit_ref && <span className="v-audit">🔗 {ans.audit_ref}</span>}
      {p.lineage && p.lineage.length > 0 &&
        <span className="v-lineage">{t.schemaLineage} {p.lineage.join(' · ')}</span>}
    </div>
  )
}

function RowsTable({ rows }) {
  if (!rows.length || typeof rows[0] !== 'object') return null
  const cols = Object.keys(rows[0]).slice(0, 5)
  return (
    <table style={{ marginTop: 10 }}>
      <thead><tr>{cols.map(c => <th key={c}>{c}</th>)}</tr></thead>
      <tbody>{rows.slice(0, 5).map((r, i) => <tr key={i}>{cols.map(c =>
        <td key={c}>{String(r[c]).slice(0, 40)}</td>)}</tr>)}</tbody></table>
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
    try { setCp(await api.copilot(name)) } catch (e) { setErr(String(e)) } finally { setLoading(false) }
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
        <div className="kv" style={{ marginTop: 8 }}>Decision-support: verify identity & sections before filing.</div>
      </div>
      {err && <div className="card" style={{ color: 'var(--bad)' }}>Error: {err}</div>}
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
        <div className="kv">{cp.prior_record.prior_count} prior FIRs (total {cp.prior_record.total_firs})</div>
        <div className="section-title" style={{ marginTop: 14 }}>{t.coAccused}</div>
        <div className="chips">{cp.co_accused.slice(0, 8).map((c, i) =>
          <span key={i} className="pill">{c.name} ({c.shared_cases})</span>)}</div>
      </div>
      <div className="card">
        <div className="section-title">{t.clockTitle}</div>
        <div className={'clock ' + klass}>{cl.status} {(!filed && cl.days_remaining != null) && `· ${cl.days_remaining}d`}</div>
        <div className="kv" style={{ marginTop: 4 }}>
          deadline {cl.chargesheet_deadline} ({cl.limitation_days}-day) · registered {cl.registered}
          {filed && <> · filed {cl.filed_on}</>}
        </div>
        <div className="section-title" style={{ marginTop: 14 }}>{t.suggested}</div>
        <table><thead><tr><th>IPC</th><th>BNS</th><th>Title</th></tr></thead>
          <tbody>{cp.suggested_sections.map((s, i) => <tr key={i}>
            <td>{s.code}</td><td>{s.bns_equivalent || '—'}</td><td>{s.title}</td></tr>)}</tbody></table>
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
      <div style={{ overflowX: 'auto' }}>
        <table><thead><tr><th>#</th><th>time</th><th>user</th><th>question</th><th>template</th>
          <th>conf</th><th>fairness</th><th>hash</th></tr></thead>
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
