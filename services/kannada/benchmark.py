#!/usr/bin/env python3
"""
benchmark.py — the Week-1 de-risk deliverable.

Measures REAL CPU latency of the Kannada pipeline so we know — before building any UI —
whether the live voice loop fits a usable demo budget (Critic #2's #1 stage-killer).

Run it against a deployed AppSail instance (real models) OR a local server (mock):
    python benchmark.py --url http://localhost:9000
    python benchmark.py --url https://<your-appsail-host>     # the number that matters

Reports per-endpoint cold + warm latency and the full voice round-trip
(ASR -> MT kn->en -> [query placeholder] -> MT en->kn -> TTS).
Pure stdlib (urllib) — no deps to install.
"""
import argparse
import base64
import json
import statistics
import time
import urllib.request

SAMPLE_KN = "ಚೈನ್ ಸ್ನ್ಯಾಚಿಂಗ್ ಹಾಟ್‌ಸ್ಪಾಟ್‌ಗಳನ್ನು ತೋರಿಸಿ"
SAMPLE_EN = "show chain snatching hotspots in Mysuru last quarter"
# 1 second of silence @16k mono 16-bit PCM as a stand-in utterance for ASR timing
_SILENCE_WAV_B64 = base64.b64encode(
    b"RIFF" + (36 + 32000).to_bytes(4, "little") + b"WAVEfmt " + (16).to_bytes(4, "little")
    + (1).to_bytes(2, "little") + (1).to_bytes(2, "little") + (16000).to_bytes(4, "little")
    + (32000).to_bytes(4, "little") + (2).to_bytes(2, "little") + (16).to_bytes(2, "little")
    + b"data" + (32000).to_bytes(4, "little") + b"\x00" * 32000
).decode()


def _post(url, path, payload):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url.rstrip("/") + path, data=data,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=120) as r:
        body = json.loads(r.read())
    return (time.time() - t0) * 1000, body


def _get(url, path):
    with urllib.request.urlopen(url.rstrip("/") + path, timeout=30) as r:
        return json.loads(r.read())


def time_endpoint(url, path, payload, n):
    samples = []
    for _ in range(n):
        ms, _ = _post(url, path, payload)
        samples.append(ms)
    return samples


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:9000")
    ap.add_argument("--runs", type=int, default=5, help="warm runs per endpoint")
    args = ap.parse_args()

    print(f"Target: {args.url}")
    health = _get(args.url, "/health")
    print("Health:", json.dumps(health))
    roles = set(health.get("roles") or [])
    print("\nWarming up…")
    print(_post(args.url, "/warmup", {})[1])

    # services are deployed per-role (mt / asr / tts); benchmark only what THIS instance serves
    all_cases = [
        ("/translate kn->en", "/translate", {"text": SAMPLE_KN, "src": "kn", "tgt": "en"}, "mt"),
        ("/translate en->kn", "/translate", {"text": SAMPLE_EN, "src": "en", "tgt": "kn"}, "mt"),
        ("/ner", "/ner", {"text": SAMPLE_KN, "lang": "kn"}, "ner"),
        ("/asr (1s utt)", "/asr", {"audio_b64": _SILENCE_WAV_B64, "sample_rate": 16000, "lang": "kn"}, "asr"),
        ("/tts", "/tts", {"text": SAMPLE_KN, "lang": "kn"}, "tts"),  # kn text: mms-tts-kan is Kannada-only
    ]
    cases = [(l, p, b) for (l, p, b, role) in all_cases if role in roles]
    skipped = [l for (l, p, b, role) in all_cases if role not in roles]
    if skipped:
        print(f"(skipping endpoints this instance doesn't serve: {', '.join(skipped)})")

    print(f"\n{'endpoint':22s} {'cold(ms)':>10s} {'warm p50(ms)':>14s} {'warm p95(ms)':>14s}")
    print("-" * 64)
    voice_warm = {}
    for label, path, payload in cases:
        cold, _ = _post(args.url, path, payload)          # first (post-warmup) call
        warm = time_endpoint(args.url, path, payload, args.runs)
        p50 = statistics.median(warm)
        p95 = sorted(warm)[max(0, int(len(warm) * 0.95) - 1)]
        voice_warm[label] = p50
        print(f"{label:22s} {cold:>10.0f} {p50:>14.0f} {p95:>14.0f}")

    # full live voice round-trip estimate (the on-stage worst case)
    rt = (voice_warm.get("/asr (1s utt)", 0) + voice_warm.get("/translate kn->en", 0)
          + voice_warm.get("/translate en->kn", 0) + voice_warm.get("/tts", 0))
    print("-" * 64)
    partial = " — PARTIAL (this instance lacks some voice roles; sum the per-service runs)" \
        if not {"mt", "asr", "tts"} <= roles else ""
    print(f"Est. voice round-trip (ASR+MT×2+TTS, excl. query/LLM): {rt:.0f} ms{partial}")
    print("NOTE: add the NL-routing + Qwen + ZCQL time to get the true on-stage latency.")
    print("Decision rule: if this blows the budget on real models, voice = pre-cached flourish, "
          "typed-Kannada (MT-only) = the live path.")


if __name__ == "__main__":
    main()
