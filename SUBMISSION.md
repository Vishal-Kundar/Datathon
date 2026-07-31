# KSP Datathon 2026 submission pack, Team Aurora

Everything the submission form asks for. Paste the fields, upload the deck.

Challenge / problem statement: **PS2, AI-Driven Crime Analytics & Visualization
Platform** (with a conversational natural-language layer).

---

## 1. Prototype Brief (paste into the 1024-character field)

> Verified at **1017 of 1024** characters including the blank lines (1009
> without them). That is only 7 characters of headroom, so do not add a word
> to it without re-counting. If the form rejects it, delete
> " (Reflection of Justice)" from the first line to buy 24 characters.

```
Pratibimba Nyaya (Reflection of Justice) is a Catalyst-native crime intelligence platform for the Karnataka State Police.

PROBLEM (PS2): Karnataka's crime records are dirty, siloed and Excel-bound. Officers cannot query them, and AI tools that promise access either invent answers (text-to-SQL is ~10% accurate on real police schemas) or amplify arrest bias.

SOLUTION: Ask in English or Kannada, get an answer that carries its evidence. The LLM never writes a query; it only classifies into 15 verified ZCQL templates. Every answer ships the exact query, source rows, calibrated confidence, caveats and a SHA-256 audit reference. A Fairness Guard suppresses discriminatory breakdowns.

STACK: React, Node, Python/FastAPI on Catalyst AppSail, Qwen 2.5 14B on QuickML, Data Store (660k rows), self-hosted AI4Bharat Kannada models on CPU.

IMPACT: SCRB analytics plus a chargesheet co-pilot that gives investigating officers time back. Measured: 93.9% routing, 100% out-of-scope refusal, ER F1 0.978, 1.4-2.2s answers.
```

## 2. GitHub Public Repository Link

```
https://github.com/Vishal-Kundar/Datathon
```

**Blocked until you flip it.** The repo is currently PRIVATE, so this link
404s for judges right now. Audited and safe to publish: no `.env` tracked, no
secret-shaped strings in any tracked file, no credential files, 101 files.

```powershell
gh auth switch --user Vishal-Kundar
gh repo edit Vishal-Kundar/Datathon --visibility public --accept-visibility-change-consequences
```

Then confirm it resolves logged out:
`curl -s -o /dev/null -w "%{http_code}" https://github.com/Vishal-Kundar/Datathon`

## 3. Prototype Deployed Link (Catalyst only)

```
https://aurora-60073648836.catalystserverless.in/app/index.html
```

Verified HTTP 200 on 2026-07-25, running the real Qwen router (`qwen · ready`),
serving the 660k-row production Data Store.

Two things to do before judging opens:

- **Warm it.** Cold AppSail costs up to 8 minutes on first request. The
  keep-warm crons (`0/4 * * * *`, Job Scheduling, created in Dev targeting prod)
  must be enabled during the judging window. Cost is about Rs 15 to 16 per day,
  so delete them after the event.
- **Know the fallback.** `?demo=1` replays a frozen cache with no backend
  dependency. Worth putting in your own notes in case a judge hits a cold start.

## 4. Demo Video Link (public)

**Needs your upload.** The file is built and verified:

- `ksp-demo.mp4`, 178.3 s (2:58), 1920x1080 at 30 fps, 25.5 MB, narrated and captioned.
  Voice: Sarvam `bulbul:v3` speaker `aditya` at pace 1.10. The previous `abhilash` cut is
  kept as `ksp-demo-abhilash-previous.mp4` in case you want it back.

Upload as an **unlisted YouTube** video (survives traffic better than Drive and
never shows a permissions wall), or Google Drive set to *Anyone with the link*.
Then paste the URL in two places:

1. the submission form's Demo Video field, and
2. **slide 13 of the deck**, which currently reads `PASTE_DEMO_VIDEO_URL_HERE`.

Re-export the PDF after editing (see below).

## 5. Prototype Deck

- Source: `Aurora_KSP_Datathon_2026_Prototype_Deck.pptx`
- Upload: `Aurora_KSP_Datathon_2026_Prototype_Deck.pdf` (1.16 MB, limit 5 MB)

Built on the organizers' official template, all 16 slides, template artwork
untouched. Every screenshot is the live Catalyst production build, not a mock.

To regenerate the PDF after pasting the video link:

```powershell
& "C:\Program Files\LibreOffice\program\soffice.exe" --headless --norestore `
  --convert-to pdf --outdir "D:\Loans and Insurance\datathon" `
  "D:\Loans and Insurance\datathon\Aurora_KSP_Datathon_2026_Prototype_Deck.pptx"
```

---

## Deck contents

| # | Slide | What is on it |
|---|---|---|
| 1 | Team Details | Aurora, Vishal Kundar, size 1, PS2 |
| 2 | Brief | Problem, solution, the four load-bearing ideas |
| 3 | Opportunities | Differentiation, how it solves PS2, the USP |
| 4 | Features | Analytics, networks, conversational layer, officer workflow |
| 5 | Process flow | How one question travels through the system |
| 6 | Wireframes | The shipped console, English and Kannada |
| 7 | Architecture | 100% Catalyst, four layers |
| 8 | Technologies | Frontend, backend, AI/ML, Indic stack, data, engineering |
| 9 | Catalyst services | Eleven services and what each one does |
| 10 | Cost | Measured prototype cost, clearly-labelled scale-up estimates |
| 11 | Snapshots | Trust Layer, Fairness Guard suppression, audit chain |
| 12 | Benchmarking | Every measured number, with the caveats |
| 13 | Links | Repo, deployment, demo video |
| 14 | Future | Honest status, what is next, ethics and law |
| 15 | Co-pilot | The hero feature, full slide |

## One number to be aware of

The deck reports **93.9%** NL routing accuracy, not the 97.6% in the README.
Both are real: 97.6% was a 41-question eval on 2026-06-15, and 93.9% is the
larger 49-question eval measured against production on 2026-07-20. The later,
larger number is the honest one to submit, and a project whose entire thesis is
"it never gives a silent wrong answer" cannot cherry-pick its older, smaller,
better eval. If a judge asks, that answer is a credibility gain, not a loss.

Worth fixing the README to match before the repo goes public.

## Pre-submit checklist

- [x] Repo public and anonymously reachable — re-verified 2026-07-29.
- [x] Demo video reachable through YouTube oEmbed — re-verified 2026-07-29.
- [x] Slide 13 contains `https://youtu.be/uAAzJrJvpAY`; PDF timestamp is 33 seconds after the PPTX export — re-verified 2026-07-29.
- [ ] Deployed link warm, keep-warm crons enabled
- [x] PDF is under 5 MB (1,156,993 bytes) — re-verified 2026-07-29.
- [ ] All four links tested from a device that is not signed in as you
- [x] Keep-warm crons deleted after the event — confirmed by Vishal 2026-07-29.
