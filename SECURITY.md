# Security Policy

## Supported Versions

| Version | Supported |
| :--- | :--- |
| `0.0.x` | Yes |

## Security Design
- **Zero Third-Party Supply-Chain Attack Surface:** `costanatomy` uses **0** external PyPI runtime dependencies (`dependencies = []`).
- **XML & HTML Escaping:** Both `export_xlsx.py` (OOXML) and `export_html.py` escape untrusted text strings and JSON payloads.

## Reporting a Vulnerability
Please report security vulnerabilities privately via email to **kareem@kareemsafwat.com** rather than opening a public issue.
