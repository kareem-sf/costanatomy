"""Pure-stdlib unit tests for costanatomy.__main__ CLI and costanatomy.connectors."""

from __future__ import annotations

import http.client
import io
import json
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from costanatomy import __version__
from costanatomy.__main__ import main as cli_main
from costanatomy.connectors import (
    MAX_FX_RESPONSE_BYTES,
    USER_AGENT,
    _StrictHTTPSRedirectHandler,
    fetch_fx_rates,
)


REPO_ROOT = Path(__file__).resolve().parent.parent


class _FakeHTTPResponse:
    def __init__(self, body: bytes, url: str = "https://open.er-api.com/v6/latest/USD") -> None:
        self._buf = io.BytesIO(body)
        self._url = url

    def read(self, amt: int | None = None) -> bytes:
        return self._buf.read() if amt is None else self._buf.read(amt)

    def geturl(self) -> str:
        return self._url

    def __enter__(self) -> _FakeHTTPResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None


class TestCLIAndConnectors(unittest.TestCase):
    def test_connector_version_currency_validation_and_redirect_ssrf_blocking(self) -> None:
        self.assertIn(__version__, USER_AGENT)

        for bad_base in ("", "US", "USDX", "USD EUR", "USD\r\nX-Inj: 1", "../../etc/passwd", "123", None):
            res = fetch_fx_rates(bad_base)  # type: ignore[arg-type]
            self.assertEqual(res["status"], "error", f"Accepted invalid base {bad_base!r}")

        self.assertEqual(fetch_fx_rates("USD", timeout=-1)["status"], "error")
        self.assertEqual(fetch_fx_rates("USD", timeout=True)["status"], "error")

        # Verify _StrictHTTPSRedirectHandler blocks protocol downgrade and cross-host SSRF redirects
        handler = _StrictHTTPSRedirectHandler()
        orig_req = urllib.request.Request("https://open.er-api.com/v6/latest/USD")
        for unsafe_target in (
            "http://open.er-api.com/v6/latest/USD",
            "http://127.0.0.1:8080/admin",
            "http://169.254.169.254/latest/meta-data/",
            "https://evil.example.com/v6/latest/USD",
            "ftp://open.er-api.com/file",
            "file:///etc/passwd",
        ):
            with self.assertRaises(urllib.error.URLError, msg=f"Failed to block redirect -> {unsafe_target}"):
                handler.redirect_request(orig_req, None, 302, "Found", {}, unsafe_target)

        # Same-host HTTPS redirect is permitted
        safe_redir = handler.redirect_request(orig_req, None, 302, "Found", {}, "/v6/latest/EUR")
        self.assertIsNotNone(safe_redir)

    def test_connector_mocked_payloads_size_cap_iso_date_and_network_errors(self) -> None:
        valid_payload = json.dumps(
            {
                "result": "success",
                "time_last_update_utc": "Sun, 21 Dec 2026 00:02:31 +0000",
                "rates": {"EGP": 53.9221, "SAR": 3.75, "BAD": -5, "BOOL": True},
            }
        ).encode("utf-8")

        with mock.patch("urllib.request.urlopen", return_value=_FakeHTTPResponse(valid_payload)):
            out = fetch_fx_rates(" usd ")
            self.assertEqual(out["status"], "ok")
            self.assertEqual(out["base"], "USD")
            self.assertEqual(out["as_of"], "2026-12-21")
            self.assertEqual(out["rates"], {"EGP": 53.9221, "SAR": 3.75})

        # Oversized (> 1 MiB) response blocked
        huge_body = b"x" * (MAX_FX_RESPONSE_BYTES + 10)
        with mock.patch("urllib.request.urlopen", return_value=_FakeHTTPResponse(huge_body)):
            self.assertEqual(fetch_fx_rates("USD")["status"], "error")

        # Non-dict JSON & null rates handled cleanly without AttributeError
        for bad_json in (b"[1, 2, 3]", b'{"result": "success", "rates": null}'):
            with mock.patch("urllib.request.urlopen", return_value=_FakeHTTPResponse(bad_json)):
                self.assertEqual(fetch_fx_rates("USD")["status"], "error")

        # HTTPException / URLError returns status="offline"
        with mock.patch("urllib.request.urlopen", side_effect=http.client.RemoteDisconnected("closed")):
            self.assertEqual(fetch_fx_rates("USD")["status"], "offline")

    def test_cli_analyze_exports_error_codes_cp1252_and_fx_subcommand(self) -> None:
        example_json = REPO_ROOT / "examples" / "sah_5209_single_8m_egypt.json"
        with tempfile.TemporaryDirectory() as tmp_s:
            tmp = Path(tmp_s)
            out_json = tmp / "res.json"
            out_xlsx = tmp / "res.xlsx"
            out_html = tmp / "res.html"

            buf_out = io.StringIO()
            with mock.patch("sys.stdout", buf_out):
                rc = cli_main(
                    [
                        "analyze",
                        str(example_json),
                        "--json-out",
                        str(out_json),
                        "--xlsx",
                        str(out_xlsx),
                        "--html",
                        str(out_html),
                        "--chat",
                    ]
                )
            self.assertEqual(rc, 0)
            self.assertTrue(out_json.is_file())
            self.assertTrue(out_xlsx.is_file())
            self.assertTrue(out_html.is_file())
            self.assertIn("CostAnatomy", buf_out.getvalue())

            # Simulate Windows cp1252 stdout stream on Arabic graph (must never raise UnicodeEncodeError)
            raw_bytes_buf = io.BytesIO()
            cp1252_stream = io.TextIOWrapper(raw_bytes_buf, encoding="cp1252", errors="strict")
            with mock.patch("sys.stdout", cp1252_stream):
                rc_cp = cli_main(["analyze", str(example_json), "--no-sensitivity"])
            cp1252_stream.flush()
            self.assertEqual(rc_cp, 0)
            self.assertGreater(len(raw_bytes_buf.getvalue()), 100)

            # Error handling returns exit code 2 without tracebacks on directory, bad UTF-8, or missing file
            bad_bin = tmp / "bad.json"
            bad_bin.write_bytes(b"\xff\xfe\x00\x81")
            for bad_arg in (str(tmp), str(bad_bin), str(tmp / "missing.json")):
                err_buf = io.StringIO()
                with mock.patch("sys.stderr", err_buf):
                    rc_err = cli_main(["analyze", bad_arg])
                self.assertEqual(rc_err, 2)
                self.assertIn("ERROR:", err_buf.getvalue())

        # CLI fx subcommand: valid target -> exit 0, unknown target -> exit 2 on stderr
        mock_fx = {
            "status": "ok",
            "base": "USD",
            "as_of": "2026-12-21",
            "source_url": "https://open.er-api.com/v6/latest/USD",
            "rates": {"EGP": 53.9221},
        }
        with mock.patch("costanatomy.__main__.fetch_fx_rates", return_value=mock_fx):
            out_b = io.StringIO()
            with mock.patch("sys.stdout", out_b):
                self.assertEqual(cli_main(["fx", "--base", "USD", "--target", " egp "]), 0)
            parsed = json.loads(out_b.getvalue())
            self.assertEqual(parsed["rate"], 53.9221)
            self.assertIn("USD", parsed["fx_rates_entry"])

            err_b = io.StringIO()
            with mock.patch("sys.stderr", err_b):
                self.assertEqual(cli_main(["fx", "--base", "USD", "--target", "ZZZZ"]), 2)
            self.assertEqual(json.loads(err_b.getvalue())["status"], "error")


if __name__ == "__main__":
    unittest.main()
