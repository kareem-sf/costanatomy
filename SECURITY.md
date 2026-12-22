# Security Policy

## Supported Versions

| Version | Supported |
| :--- | :--- |
| `0.0.x` | Yes |

## Local & Private Processing

- **Zero Third-Party Supply-Chain Attack Surface:** `costanatomy` uses **0** external PyPI runtime dependencies (`dependencies = []`, 100% Python 3 Standard Library).
- **Offline Deterministic Core (`costanatomy analyze`):** All Cost-Graph calculations and `.xlsx` / `.html` / Markdown exports run locally inside your Python environment or AI sandbox without transmitting BOQ data, prices, or generated reports to external servers.
- **Optional FX Reference Helper (`costanatomy fx`):** Only when `costanatomy fx` (`costanatomy/connectors.py`) is explicitly invoked does the CLI issue a read-only HTTPS `GET` request to `https://open.er-api.com/v6/latest/<BASE>` (enforcing 3-letter ISO currency codes, HTTPS-only same-host connection handling, and bounded response reads), falling back gracefully when offline.
- **XML, HTML & Markdown Escaping:** `export_xlsx.py` (OOXML), `export_html.py` (HTML5 + embedded JSON), and `export_chat.py` sanitize untrusted strings, illegal XML control/non-character code points, and script breakout sequences.

## Reporting a Vulnerability

Please report security vulnerabilities privately via [GitHub Security Advisories](https://github.com/kareem-sf/costanatomy/security/advisories/new) or by email to **kareem@kareemsafwat.com** rather than opening a public issue.
