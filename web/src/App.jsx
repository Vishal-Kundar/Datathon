import React, { useEffect, useState } from 'react'
import { api } from './api'
import { MapView, TrendChart, NetworkGraph } from './viz'

const EXAMPLES = [
  'show chain snatching hotspots in Mysuru last quarter',
  'trend of cybercrime in Bengaluru over the last year',
  'show the network around TID002350',
  'which stations are overloaded in Bengaluru',
  'what is the BNS equivalent of IPC 420',
  'correlate property crime with youth unemployment across districts',
]

export default function App() {
  const [tab, setTab] = useState('ask')
  const [health, setHealth] = useState(null)
  useEffect(() => { api.health().then(setHealth).catch(() => setHealth({ status: 'offline' })) }, [])
  return (
    <div className="app">
      <div className="topbar">
        <div className="brand">⚖️ Pratibimba Nyaya <small>KSP Crime Intelligence · Team Aurora</small></div>
        <div className="health">
          {health ? `router: ${health.router || '—'} · ${health.status}` : 'connecting…'}
        </div>
      </div>
      <div className="tabs">
        {[['ask', 'Ask (NL)'], ['copilot', 'Chargesheet Co-pilot'], ['audit', 'Audit Trail']].map(([k, label]) => (
          <div key={k} className={'tab' + (tab === k ? ' active' : '')} onClick={() => setTab(k)}>{label}</div>
        ))}
      </div>
      <div className="main">
        {tab === 'ask' && <AskView />}
        {tab === 'copilot' && <CopilotView />}
        {tab === 'audit' && <AuditView />}
      </div>
    </div>
  )
}

function AskView() {
  const [q, setQ] = useState(EXAMPLES[0])
  const [ans, setAns] = useState(null)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState(null)
  async function run(question) {
    setLoading(true); setErr(null); setAns(null)
    try { setAns(await api.ask(question)) } catch (e) { setErr(String(e)) } finally { setLoading(false) }
  }
  return (
    <div>
      <div className="card grow">
        <div className="querybar">
          <input value={q} onChange={e => setQ(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && run(q)} placeholder="Ask in English or Kannada…" />
          <button className="btn" onClick={() => run(q)} disabled={loading}>{loading ? '…' : 'Ask'}</button>
        </div>
        <div className="chips">
          {EXAMPLES.map(x => <span key={x} className="chip" onClick={() => { setQ(x); run(x) }}>{x}</span>)}
        </div>
      </div>
      {err && <div className="card" style={{ marginTop: 16, color: 'var(--bad)' }}>Error: {err}
        <div className="muted">Is the analytics service running? (cd services/analytics &amp;&amp; python3 api.py)</div></div>}
      {ans && <div style={{ marginTop: 16 }}><Answer ans={ans} /></div>}
    </div>
  )
}

function Answer({ ans }) {
  if (ans.needs_disambiguation)
    return <div className="card"><div className="section-title">Clarification needed</div>
      <div className="answer">{ans.disambiguation_question || 'Please clarify your question.'}</div>
      <div className="kv">The system refuses to guess rather than risk a wrong answer.</div></div>
  if (!ans.supported)
    return <div className="card"><div className="answer">Not supported</div>
      <div className="kv">{ans.message}</div></div>
  return (
    <div className="row">
      <div className="card grow"><TrustPanel ans={ans} /></div>
      <div className="card grow"><Viz ans={ans} /></div>
    </div>
  )
}

function TrustPanel({ ans }) {
  const band = ans.confidence_band || 'low'
  const p = ans.provenance || {}
  return (
    <div>
      <div className="section-title">Answer</div>
      <div className="answer">{ans.answer}</div>
      <div style={{ marginBottom: 10 }}>
        <span className={'band ' + band}>{band.toUpperCase()} · {Math.round((ans.confidence || 0) * 100)}%</span>
        {ans.router_confidence != null && <span className="kv" style={{ marginLeft: 10 }}>
          routing conf {Math.round(ans.router_confidence * 100)}%</span>}
      </div>
      {(ans.confidence_reasons || []).map((r, i) => <div key={i} className="kv">• {r}</div>)}
      {(ans.caveats || []).map((c, i) => <div key={i} className="caveat">⚠ {c}</div>)}
      {ans.fairness && ans.fairness.action !== 'none' && (ans.fairness.reasons || []).map((r, i) =>
        <div key={i} className="caveat fair">🛡 {r}</div>)}
      <div className="section-title" style={{ marginTop: 14 }}>Provenance (Trust Layer)</div>
      <div className="kv">method: {p.method} · n = {p.n}</div>
      {p.query && <div className="mono">{p.query}</div>}
      {p.sample_rows && p.sample_rows.length > 0 && <RowsTable rows={p.sample_rows} />}
      {ans.audit_ref && <div className="kv" style={{ marginTop: 8 }}>🔗 audit: {ans.audit_ref}</div>}
    </div>
  )
}

function RowsTable({ rows }) {
  if (!rows.length || typeof rows[0] !== 'object') return null
  const cols = Object.keys(rows[0]).slice(0, 5)
  return (
    <table style={{ marginTop: 8 }}>
      <thead><tr>{cols.map(c => <th key={c}>{c}</th>)}</tr></thead>
      <tbody>{rows.slice(0, 5).map((r, i) => <tr key={i}>{cols.map(c =>
        <td key={c}>{String(r[c]).slice(0, 40)}</td>)}</tr>)}</tbody>
    </table>
  )
}

function Viz({ ans }) {
  const t = ans.template_id, p = ans.payload || {}
  if (t === 'hotspot_by_area_time')
    return <><div className="section-title">Hotspot map</div>
      <MapView cells={p.grid_cells || []} clusters={p.clusters || []} /></>
  if (t === 'crime_trend_over_time')
    return <><div className="section-title">Trend</div><TrendChart series={p.series || []} /></>
  if (t === 'co_offender_network')
    return <><div className="section-title">Criminal network</div>
      {p.nodes ? <NetworkGraph data={p} /> : <div className="muted">No ego-network (try a person/ID).</div>}</>
  return <><div className="section-title">Details</div><RowsTable rows={ans.provenance?.sample_rows || []} /></>
}

function CopilotView() {
  const [name, setName] = useState('')
  const [cp, setCp] = useState(null)
  const [err, setErr] = useState(null)
  async function run() {
    setErr(null); setCp(null)
    try { setCp(await api.copilot(name)) } catch (e) { setErr(String(e)) }
  }
  return (
    <div>
      <div className="card grow">
        <div className="section-title">Chargesheet / Case-diary Co-pilot</div>
        <div className="querybar">
          <input value={name} onChange={e => setName(e.target.value)} onKeyDown={e => e.key === 'Enter' && run()}
            placeholder="Accused name (resolved to a canonical identity)…" />
          <button className="btn" onClick={run}>Build packet</button>
        </div>
        <div className="kv" style={{ marginTop: 6 }}>Decision-support: verify identity &amp; sections before filing.</div>
      </div>
      {err && <div className="card" style={{ marginTop: 16, color: 'var(--bad)' }}>Error: {err}</div>}
      {cp && cp.found === false && <div className="card" style={{ marginTop: 16 }}>{cp.message}</div>}
      {cp && cp.found && <CopilotPacket cp={cp} />}
    </div>
  )
}

function CopilotPacket({ cp }) {
  const cl = cp.limitation_clock || {}
  const klass = cl.status === 'OVERDUE' ? 'OVERDUE' : cl.status === 'on track' ? 'on' : 'due'
  return (
    <div className="row" style={{ marginTop: 16 }}>
      <div className="card grow">
        <div className="section-title">Accused & current case</div>
        <div className="answer">{cp.accused}</div>
        <div className="kv">{cp.current_case.fir_id} · {cp.current_case.category} · {cp.current_case.status}</div>
        <div className="kv" style={{ marginTop: 6 }}>{cp.current_case.narrative}</div>
        <div className="section-title" style={{ marginTop: 14 }}>Prior record</div>
        <div className="kv">{cp.prior_record.prior_count} prior FIRs (total {cp.prior_record.total_firs})</div>
        <div className="section-title" style={{ marginTop: 14 }}>Co-accused network</div>
        <div className="chips">{cp.co_accused.slice(0, 8).map((c, i) =>
          <span key={i} className="pill">{c.name} ({c.shared_cases})</span>)}</div>
      </div>
      <div className="card grow">
        <div className="section-title">BNSS limitation clock</div>
        <div className={'clock ' + klass}>{cl.status} {cl.days_remaining != null && `· ${cl.days_remaining}d`}</div>
        <div className="kv">deadline {cl.chargesheet_deadline} ({cl.limitation_days}-day) · registered {cl.registered}</div>
        <div className="section-title" style={{ marginTop: 14 }}>Suggested sections (IPC → BNS)</div>
        <table><thead><tr><th>IPC</th><th>BNS</th><th>Title</th></tr></thead>
          <tbody>{cp.suggested_sections.map((s, i) => <tr key={i}>
            <td>{s.code}</td><td>{s.bns_equivalent || '—'}</td><td>{s.title}</td></tr>)}</tbody></table>
        <div className="caveat" style={{ marginTop: 12 }}>⚠ {cp.disclaimer}</div>
      </div>
    </div>
  )
}

function AuditView() {
  const [recent, setRecent] = useState([])
  const [verify, setVerify] = useState(null)
  useEffect(() => {
    api.auditRecent(20).then(d => setRecent(d.recent || [])).catch(() => {})
    api.auditVerify().then(setVerify).catch(() => {})
  }, [])
  return (
    <div className="card grow">
      <div className="section-title">Tamper-evident audit trail (SHA-256 hash chain)</div>
      {verify && <div className="answer">
        <span className={'band ' + (verify.intact ? 'high' : 'low')}>
          {verify.intact ? 'CHAIN INTACT' : 'TAMPERING DETECTED'}</span>
        <span className="kv" style={{ marginLeft: 10 }}>{verify.entries} entries</span></div>}
      <table><thead><tr><th>#</th><th>time</th><th>user</th><th>question</th><th>template</th>
        <th>conf</th><th>fairness</th><th>hash</th></tr></thead>
        <tbody>{recent.map(r => <tr key={r.seq}>
          <td>{r.seq}</td><td className="muted">{(r.ts || '').slice(11, 19)}</td><td>{r.role}</td>
          <td>{(r.question || '').slice(0, 40)}</td><td>{r.template_id}</td>
          <td>{r.confidence}</td><td>{r.fairness_action}</td>
          <td className="mono">{(r.row_hash || '').slice(0, 10)}</td></tr>)}</tbody></table>
    </div>
  )
}
