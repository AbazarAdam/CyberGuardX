# CyberGuardX technical documentation

## Architecture

One FastAPI process serves both the JSON API (`/api/*`) and the static interface, on `127.0.0.1:8000`.

```
Browser ── /api ──> main.py ─┬─ scanner/jobs ─> engine ─> netguard ─> target site
                             ├─ tools/*      ─> breach services (optional)
                             └─ db.py        ─> data/cyberguardx.db
```

Website scans run in a pool of three worker threads. The browser polls the job until it finishes. Job state is in memory; results are in SQLite.

## API

POST bodies are JSON. Errors are `{"detail": "..."}`.

| Method and path | Body or query | Result |
|---|---|---|
| `GET /api/health` | | status and version |
| `POST /api/scans` | `url`, `permission: true` | `202 {job_id}` |
| `GET /api/jobs/{id}` | | status, progress, step, `scan_id` |
| `DELETE /api/jobs/{id}` | | cancel |
| `GET /api/scans/{id}` | | full result and comparison |
| `GET /api/scans/{id}/report` | `format=html\|json\|csv` | export |
| `POST /api/url` | `url` | score, verdict, signals |
| `POST /api/email` | `email`, `consent: true` | breaches (503 if the service fails) |
| `POST /api/password` | `password`, `check_breaches` | strength |
| `POST /api/password/generate` | `mode=random\|passphrase`, `length` | password |
| `POST /api/mail-headers` | `headers` | authentication results, signals, hops |
| `GET /api/history` | `kind`, `q` | latest 100 |
| `DELETE /api/history`, `/api/history/{id}` | | delete |
| `GET /api/stats` | | dashboard figures |

## Website scanner

Checks are passive: the page, `/.well-known/security.txt`, the port 80 redirect, TLS handshakes (including one offering only TLS 1.0/1.1) and DNS lookups.

**Scoring.** Start at 100 and subtract per finding: critical 35, high 15, medium 7, low 3, info 0. A critical finding caps the score at 50. Grades: A ≥ 90, B ≥ 80, C ≥ 70, D ≥ 55, otherwise F. Area scores apply the same deductions to one category only, so the total is lower than any single area.

**Unknown is not missing.** A DNS lookup that times out is shown as "Could not check" and costs nothing.

**SPF and DMARC** are read from the registrable domain. It is derived from a short built-in list of two-part suffixes, not the full Public Suffix List, so an unlisted suffix can be read one level too high.

**Legacy TLS** can only be detected if the local OpenSSL build is able to offer it.

## Link analyzer

A rule-based score (0 to 100), the sum of weighted signals. 60 and above is "dangerous", 30 and above "suspicious". It recognises a fixed list of brands (`tools/phishing.py`), so impersonation of others is missed. It does not use reputation feeds or page content.

The rules have unit tests but no measured accuracy on a representative dataset.

## Passwords

Weak spans (common words, sequences, repeats, years) are credited with few bits; the remaining characters with the bits of their character set. Score is about `bits × 1.25`; a leaked password is capped at 10. This is an estimate and the built-in word list is short.

Generation uses Python's `secrets`. Passphrases are pronounceable made-up words with about 16.6 bits each.

## Breach lookup

`HIBP_API_KEY` set: HIBP `breachedaccount`. Otherwise XposedOrNot `breach-analytics` (free tier is rate limited and intended for personal use). Any failure is returned as an error, never as "no breaches".

## Storage

One table, `scans(id, kind, target, score, verdict, data, created_at)`; `kind` is `website`, `url` or `email`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `python` not found | Install Python 3.10+ and tick "Add to PATH" |
| Port in use | `run.bat --port 8080` |
| "Could not resolve" | Check your DNS or internet connection |
| Email check says unavailable | The free service is rate limited; wait and retry |
