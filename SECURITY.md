# Security policy

## Supported versions

| Version | Supported |
| :--- | :--- |
| `0.0.x` | Yes |

## Local processing and network scope

`costanatomy` declares zero external PyPI runtime dependencies (`dependencies = []`) and runs only on the Python 3 standard library.

Running `costanatomy analyze` executes locally in your Python environment or AI sandbox. It does not send BOQ inputs, prices, or generated `.xlsx`, `.html`, or Markdown files to external servers.

The CLI makes a network request only when you explicitly run `costanatomy fx` (`costanatomy/connectors.py`). That command sends a read-only HTTPS `GET` request to `https://open.er-api.com/v6/latest/<BASE>`, validates 3-letter ISO currency codes, restricts connections to HTTPS on the same host, bounds response size, and falls back cleanly when offline.

## Output escaping

`costanatomy/export_xlsx.py` (OOXML), `costanatomy/export_html.py` (HTML5 and embedded JSON), and `costanatomy/export_chat.py` (Markdown) escape untrusted strings, strip illegal XML control and non-character code points, and prevent `<script>` breakout sequences.

## Reporting a vulnerability

Report security issues privately through [GitHub Security Advisories](https://github.com/kareem-sf/costanatomy/security/advisories/new) or by email to `kareem@kareemsafwat.com`. Do not open a public issue for an undisclosed vulnerability.
