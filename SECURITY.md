# Security policy

## Supported versions

| Version | Supported |
| :--- | :--- |
| `0.0.x` | Yes |

## Local processing and network scope

`costanatomy` declares zero external PyPI runtime dependencies (`dependencies = []`) and runs only on the Python 3 standard library.

Running `costanatomy analyze` executes locally in your Python environment or AI sandbox. It does not send BOQ inputs, prices, or generated `.xlsx`, `.html`, or Markdown files to external servers.

The CLI makes network requests only when you explicitly run `costanatomy qsmind` or `costanatomy fx` (`costanatomy/connectors.py`). `costanatomy qsmind` sends read-only HTTPS `GET` requests to `https://qsmind.app` (using bounded `/data/prices/search.json` with a 15-item cap, a 16 MiB raw and decompressed gzip cap, an optional 15-minute auth-scoped local disk cache bypassable via `--no-cache`, optional local `COSTANATOMY_QSMIND_API_KEY` sent via `X-API-Key` without logging or caching raw secrets, and a 1-hour half-open circuit breaker on `403 {"error":"public_preview_ended"}`), while `costanatomy fx` checks QS Mind for USD pairs first (unless `--no-qsmind` is passed) and falls back to `https://open.er-api.com/v6/latest/<BASE>` (1 MiB cap). Both validate inputs strictly, restrict redirects to same-host HTTPS (loopback HTTP allowed only for local `COSTANATOMY_QSMIND_BASE_URL` testing), and degrade cleanly when offline.

## Output escaping

`costanatomy/export_xlsx.py` (OOXML), `costanatomy/export_html.py` (HTML5 and embedded JSON), and `costanatomy/export_chat.py` (Markdown) escape untrusted strings, strip illegal XML control and non-character code points, and prevent `<script>` breakout sequences.

## Reporting a vulnerability

Report security issues privately through [GitHub Security Advisories](https://github.com/kareem-sf/costanatomy/security/advisories/new) or by email to `kareem@kareemsafwat.com`. Do not open a public issue for an undisclosed vulnerability.
