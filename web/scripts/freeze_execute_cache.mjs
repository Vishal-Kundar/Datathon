#!/usr/bin/env node
/**
 * Freeze one /execute answer per template into web/public/demo_cache.json.
 *
 * WHY from the live gateway rather than a local DB: the demo cache is the network-independent
 * fallback shown to judges, so it must mirror what PRODUCTION would have answered. Rebuilding
 * from a freshly generated synthetic dataset would mint a different world (different totals,
 * different TIDs, different Crime Numbers) and the offline answers would stop matching the
 * live ones.
 *
 * Additive by design: it only writes the top-level `execute` key and leaves the existing
 * `ask` / `feed` / `copilot_examples` / `audit` blocks untouched, so nothing that already
 * works offline can regress. A .bak copy is written before the file is replaced.
 *
 * Usage:
 *   node web/scripts/freeze_execute_cache.mjs [--base <gateway-url>] [--dry]
 */
import { readFileSync, writeFileSync, copyFileSync, existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'

const HERE = dirname(fileURLToPath(import.meta.url))
const REPO = resolve(HERE, '..', '..')
const TEMPLATES = resolve(REPO, 'nl-routing', 'templates.json')
const DEFAULTS = resolve(REPO, 'web', 'src', 'template-defaults.json')
const CACHE = resolve(REPO, 'web', 'public', 'demo_cache.json')
// Deliberately OUTSIDE public/: everything under public/ is copied verbatim into dist/ and
// deployed, so a backup written next to the original would ship a stale 60 kB copy of the
// demo cache to production.
const BACKUP = resolve(REPO, 'web', 'demo_cache.json.bak')

const argv = process.argv.slice(2)
const arg = (name, fallback) => {
  const i = argv.indexOf(name)
  return i >= 0 && argv[i + 1] ? argv[i + 1] : fallback
}
const DRY = argv.includes('--dry')
const BASE = (arg('--base', 'https://aurora-60073648836.catalystserverless.in/server/gateway'))
  .replace(/\/+$/, '')
// Only these template ids (comma separated). Results MERGE into any existing execute block.
const ONLY = (arg('--only', '') || '').split(',').map(s => s.trim()).filter(Boolean)
// Seconds to wait between calls. These are CPU-bound queries over 60k rows in one container:
// running fifteen of them back to back on 2026-07-21 saturated it, the platform restarted it,
// and production was unusable for about twelve minutes. Pace them.
const GAP = Number(arg('--gap', '20'))
const sleep = ms => new Promise(r => setTimeout(r, ms))

const catalog = JSON.parse(readFileSync(TEMPLATES, 'utf8'))
const defaults = JSON.parse(readFileSync(DEFAULTS, 'utf8'))
const templates = (catalog.templates || [])
  .filter(t => t.id !== 'OUT_OF_SCOPE')
  .filter(t => !ONLY.length || ONLY.includes(t.id))

// Slots exactly as the Browse cards send them (see web/src/catalog.js).
function slotsFor(id) {
  const slots = { ...(defaults.defaultSlots[id] || {}) }
  const gate = defaults.needsInput[id]
  if (gate) slots[gate.slot] = gate.example
  return slots
}

async function run(id, slots) {
  const r = await fetch(`${BASE}/execute`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ template_id: id, slots }),
  })
  if (!r.ok) throw new Error(`HTTP ${r.status}`)
  return r.json()
}

let backedUp = false
function persist(frozenSoFar) {
  const cache = existsSync(CACHE) ? JSON.parse(readFileSync(CACHE, 'utf8')) : {}
  const askCount = Object.keys(cache.ask || {}).length
  if (!backedUp) { copyFileSync(CACHE, BACKUP); backedUp = true }
  // MERGE, never replace: a --only run must not delete templates frozen by an earlier run.
  cache.execute = { ...(cache.execute || {}), ...frozenSoFar }
  writeFileSync(CACHE, JSON.stringify(cache, null, 1))
  // The `ask` block is what the NL path falls back to; assert we never disturb it.
  const after = JSON.parse(readFileSync(CACHE, 'utf8'))
  if (Object.keys(after.ask || {}).length !== askCount) {
    console.error(`\nASSERTION FAILED: ask entries changed ${askCount} -> ${Object.keys(after.ask || {}).length}`)
    process.exit(1)
  }
}

console.log(`gateway: ${BASE}`)
console.log(`templates: ${templates.length}   gap: ${GAP}s\n`)

const frozen = {}
const failed = []
let first = true
for (const t of templates) {
  if (!first) await sleep(GAP * 1000)
  first = false
  const slots = slotsFor(t.id)
  try {
    const ans = await run(t.id, slots)
    // An unsupported / disambiguation-seeking answer is a real result, but it is not worth
    // freezing as a demo panel: record it as a miss so the coverage line stays honest.
    if (!ans || ans.supported === false || ans.needs_disambiguation) {
      failed.push([t.id, ans && ans.needs_disambiguation ? 'needs disambiguation' : 'unsupported'])
      console.log(`  SKIP  ${t.id.padEnd(30)} ${ans && ans.needs_disambiguation ? 'needs disambiguation' : 'unsupported'}`)
      continue
    }
    frozen[t.id] = ans
    const n = (ans.provenance && ans.provenance.n) != null ? `n=${ans.provenance.n}` : ''
    console.log(`  ok    ${t.id.padEnd(30)} ${String(ans.answer || '').slice(0, 62)} ${n}`)
    // Persist after EVERY success. This script talks to a service that has proven it can be
    // saturated and restarted, so the run may have to be interrupted; losing an hour of
    // successful calls because the write only happened at the end is not acceptable.
    if (!DRY) persist(frozen)
  } catch (e) {
    failed.push([t.id, e.message])
    console.log(`  FAIL  ${t.id.padEnd(30)} ${e.message}`)
  }
}

console.log(`\nfrozen ${Object.keys(frozen).length}/${templates.length}`)
if (failed.length) for (const [id, why] of failed) console.log(`  missing: ${id} (${why})`)

if (DRY) { console.log('\n--dry: demo_cache.json not written'); process.exit(0) }
if (!Object.keys(frozen).length) { console.error('\nnothing frozen; demo_cache.json unchanged'); process.exit(1) }

const total = Object.keys(JSON.parse(readFileSync(CACHE, 'utf8')).execute || {}).length
console.log(`\nwrote ${CACHE}\n  execute block now holds ${total} templates\n  backup: ${BACKUP} (outside public/, so it is never deployed)`)
