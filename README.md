# CyberGuardX

A security toolkit that runs on your own computer: scan websites you are responsible for, check suspicious links and emails, look up breaches and test passwords.

![CyberGuardX overview screen (shown with sample data)](docs/screenshot.png)

## What it does

| Tool | What you get |
|------|--------------|
| **Website scanner** | A to F grade for HTTPS, certificate, security headers, cookies, SPF/DMARC/DNSSEC/CAA. Each finding has a fix (Nginx, Apache, Express, IIS), an OWASP category and a CWE where one applies. Compares with your last scan. Exports a printable report, JSON or CSV. |
| **Link analyzer** | A risk score with the reason for every point: look-alike brand names, hidden destinations, raw IPs, shorteners and more. The link is never opened. |
| **Email breach check** | Real breach data from [XposedOrNot](https://xposedornot.com), or [Have I Been Pwned](https://haveibeenpwned.com/API/Key) if you set `HIBP_API_KEY`. |
| **Password lab** | Strength estimate that understands common words and patterns, leak check through [Pwned Passwords](https://haveibeenpwned.com/Passwords), and a secure generator. |
| **Email header analyzer** | SPF, DKIM and DMARC results, sender mismatches and the delivery path, to spot spoofed mail. |
| **History** | Search, review and delete past checks. |

Light and dark themes. Works on narrow screens. No account, no tracking, no build step.

## Quick start

You need [Python 3.10 or newer](https://www.python.org/downloads/) and, for the first run, an internet connection.

**Windows**

```powershell
git clone https://github.com/AbazarAdam/CyberGuardX.git
cd CyberGuardX
.\run.bat
```

**macOS / Linux**

```sh
git clone https://github.com/AbazarAdam/CyberGuardX.git
cd CyberGuardX
./run.sh
```

The browser opens **http://127.0.0.1:8000**. Press `Ctrl+C` in the terminal to stop.
Use `--port 8080` if port 8000 is busy.

## What leaves your computer

| Action | Sent to | What is sent |
|--------|---------|--------------|
| Website scan | The site you scan, and your DNS resolver | Ordinary web requests, TLS handshakes and DNS lookups |
| Email breach check (you tick consent) | XposedOrNot or Have I Been Pwned | The email address |
| Password leak check (optional) | api.pwnedpasswords.com | The first 5 characters of the password's SHA-1 hash |
| Link and header analysis | Nobody | Nothing |

History is stored in `data/cyberguardx.db`. Passwords and pasted headers are never stored, email addresses are masked, and query strings are removed from saved links.

## Settings

| Variable | Default | Purpose |
|----------|---------|---------|
| `HIBP_API_KEY` | empty | Use Have I Been Pwned for email checks (paid key) |
| `CGX_SCAN_LIMIT` | `10` | Website scans per 10 minutes |
| `CGX_DB_PATH` | `data/cyberguardx.db` | History database location |
| `CGX_ENABLE_DOCS` | off | Set to `1` for API docs at `/api/docs` (loads Swagger UI from a CDN) |
| `CGX_ALLOWED_HOSTS` | `127.0.0.1,localhost` | Accepted `Host` headers |

## Important limits

- **Scan only sites you own or have written permission to test.** Checks are passive, but permission is still your responsibility.
- A good grade does not mean a site has no vulnerabilities. This is not a penetration test or a compliance audit.
- The link analyzer judges the address, not the page. "Low risk" is not a guarantee.
- "No known breaches" means none in the service's data.
- There are no user accounts. Do not expose the app to a network or the internet.

## Development

```sh
pip install -r backend/requirements-dev.txt
python -m pytest backend/tests
```

```
backend/app/
  main.py        API, security middleware, static files
  netguard.py    SSRF-safe networking
  scanner/       website checks, scoring, background jobs
  tools/         links, passwords, breaches, email headers
  db.py          history (SQLite)
  report.py      HTML and CSV export
frontend/        HTML, CSS and JavaScript modules
```

More detail: [technical docs](TECHNICAL_DOCS.md) · [security policy](SECURITY.md) · [changelog](CHANGELOG.md)

## Author

**Abazar Adam** · [GitHub](https://github.com/AbazarAdam/) · [LinkedIn](https://www.linkedin.com/in/abazaradam/)

## License

[MIT](LICENSE) © 2026 Abazar Adam
