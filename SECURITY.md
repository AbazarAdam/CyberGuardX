# Security policy

## Reporting a vulnerability

Please report it privately through the repository's **Security** tab ("Report a vulnerability") if enabled, or contact [@AbazarAdam](https://github.com/AbazarAdam). Do not include exploit details in a public issue.

## Design

CyberGuardX is a single-user app bound to `127.0.0.1`.

| Threat | Protection |
|--------|------------|
| Scanner used to reach internal services (SSRF) | Only ports 80/443; every resolved address must be public; the socket is pinned to the checked address; every redirect is re-checked |
| Another website driving the local app | `Host` allow-list (DNS rebinding), `Origin` check and JSON-only writes (CSRF), no CORS |
| Hostile content from scanned sites or emails | The interface inserts text only, never HTML; strict Content-Security-Policy; reports are escaped; CSV formulas neutralised |
| Sensitive data at rest | Passwords and headers never stored; emails masked; query strings and cookie values not saved |
| Resource abuse | Rate limits, bounded job queue, request and response size limits, timeouts |

## Known limits

- No authentication. Anyone with access to your computer account can read the history.
- The history database is not encrypted.
- Dependencies are version ranges, not a hash-locked set.
