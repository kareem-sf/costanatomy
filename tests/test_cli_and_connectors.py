"""Pure-stdlib unit tests for costanatomy.__main__ CLI and costanatomy.connectors."""

from __future__ import annotations

import gzip
import http.client
import io
import json
import os
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

from costanatomy import __version__
from costanatomy.__main__ import build_parser, main as cli_main
from costanatomy.connectors import (
    MAX_FX_RESPONSE_BYTES,
    MAX_QSMIND_RESPONSE_BYTES,
    QSMIND_CIRCUIT_COOLDOWN_SECONDS,
    QSMIND_PRICES_SEARCH_MAX_LIMIT,
    USER_AGENT,
    _SameOriginLoopbackRedirectHandler,
    _StrictHTTPSRedirectHandler,
    _normalize_market_unit_key,
    _reset_qsmind_circuit_breaker,
    fetch_fx_rates,
    fetch_qsmind_dir,
    fetch_qsmind_fx_rate,
    fetch_qsmind_history,
    fetch_qsmind_prices,
    fetch_qsmind_summary,
)


REPO_ROOT = Path(__file__).resolve().parent.parent


class _FakeHTTPResponse:
    def __init__(
        self,
        body: bytes,
        url: str = "https://open.er-api.com/v6/latest/USD",
        headers: dict[str, str] | None = None,
    ) -> None:
        self._buf = io.BytesIO(body)
        self._url = url
        self.headers = headers or {}

    def read(self, amt: int | None = None) -> bytes:
        return self._buf.read() if amt is None else self._buf.read(amt)

    def geturl(self) -> str:
        return self._url

    def __enter__(self) -> _FakeHTTPResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None


class TestCLIAndConnectors(unittest.TestCase):
    def setUp(self) -> None:
        _reset_qsmind_circuit_breaker()

    def tearDown(self) -> None:
        _reset_qsmind_circuit_breaker()

    def test_python314_argparse_help_builds_cleanly(self) -> None:
        parser = build_parser()
        self.assertIn("costanatomy", parser.format_help())
        for argv in (["--help"], ["analyze", "--help"], ["qsmind", "prices", "--help"], ["fx", "--help"]):
            buf = io.StringIO()
            with mock.patch("sys.stdout", buf), self.assertRaises(SystemExit) as cm:
                cli_main(argv)
            self.assertEqual(cm.exception.code, 0)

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

        # CLI fx subcommand: QS Mind primary hit, graceful fallback to open.er-api, --no-qsmind, unknown target -> exit 2
        mock_fx = {
            "status": "ok",
            "base": "USD",
            "as_of": "2026-12-21",
            "source_url": "https://open.er-api.com/v6/latest/USD",
            "rates": {"EGP": 53.9221, "QAR": 3.64},
        }
        mock_qs_fx = {
            "status": "ok",
            "provider": "qsmind",
            "base": "USD",
            "target": "QAR",
            "country_id": "qatar",
            "rate": 3.6405,
            "as_of": "2026-12-23",
            "source_url": "https://qsmind.app/en/prices/qatar",
            "fx_rates_entry": {
                "USD": {
                    "rate": 3.6405,
                    "as_of": "2026-12-23",
                    "source_url": "https://qsmind.app/en/prices/qatar",
                }
            },
        }
        with (
            mock.patch("costanatomy.__main__.fetch_qsmind_fx_rate", return_value=mock_qs_fx) as m_qs,
            mock.patch("costanatomy.__main__.fetch_fx_rates", return_value=mock_fx),
        ):
            out_qs = io.StringIO()
            with mock.patch("sys.stdout", out_qs):
                self.assertEqual(cli_main(["fx", "--base", "USD", "--target", "qar"]), 0)
            parsed_qs = json.loads(out_qs.getvalue())
            self.assertEqual(parsed_qs["provider"], "qsmind")
            self.assertEqual(parsed_qs["rate"], 3.6405)
            self.assertEqual(parsed_qs["source_url"], "https://qsmind.app/en/prices/qatar")
            m_qs.assert_called_once()

            # --no-qsmind bypasses QS Mind directly to open.er-api.com
            m_qs.reset_mock()
            out_no_qs = io.StringIO()
            with mock.patch("sys.stdout", out_no_qs):
                self.assertEqual(cli_main(["fx", "--base", "USD", "--target", " egp ", "--no-qsmind"]), 0)
            m_qs.assert_not_called()
            parsed_no_qs = json.loads(out_no_qs.getvalue())
            self.assertEqual(parsed_no_qs["rate"], 53.9221)
            self.assertIn("USD", parsed_no_qs["fx_rates_entry"])

        # Fallback when QS Mind returns offline/not_found
        with (
            mock.patch("costanatomy.__main__.fetch_qsmind_fx_rate", return_value={"status": "offline"}),
            mock.patch("costanatomy.__main__.fetch_fx_rates", return_value=mock_fx),
        ):
            out_fb = io.StringIO()
            with mock.patch("sys.stdout", out_fb):
                self.assertEqual(cli_main(["fx", "--base", "USD", "--target", " egp "]), 0)
            self.assertEqual(json.loads(out_fb.getvalue())["rate"], 53.9221)

            err_b = io.StringIO()
            with mock.patch("sys.stderr", err_b):
                self.assertEqual(cli_main(["fx", "--base", "USD", "--target", "ZZZZ"]), 2)
            self.assertEqual(json.loads(err_b.getvalue())["status"], "error")

    def test_qsmind_connectors_gzip_arabic_dynamic_markets_and_ex_vat(self) -> None:
        # 1. Dynamic summary & FX discovery (including newly added non-hardcoded market 'qatar' / 'QAR')
        summary_payload = {
            "ex_vat": True,
            "lang": "ar",
            "canonical_url": "https://qsmind.app/en/prices",
            "urls": {"en": "https://qsmind.app/en/prices", "ar": "https://qsmind.app/ar/prices"},
            "countries": [
                {
                    "id": "qatar",
                    "currency": "QAR",
                    "last_update": "2026-12-23",
                    "url": "https://qsmind.app/en/prices/qatar",
                    "urls": {"en": "https://qsmind.app/en/prices/qatar", "ar": "https://qsmind.app/ar/prices/qatar"},
                    "exchange_rate": {
                        "rate_date": "2026-12-23",
                        "local_per_usd": "3.6400",
                        "source_url": "https://qsmind.app/en/prices/qatar",
                        "urls": {"en": "https://qsmind.app/en/prices/qatar", "ar": "https://qsmind.app/ar/prices/qatar"},
                    },
                }
            ],
        }
        gz_summary = gzip.compress(json.dumps(summary_payload).encode("utf-8"))
        with mock.patch(
            "urllib.request.urlopen",
            return_value=_FakeHTTPResponse(
                gz_summary,
                url="https://qsmind.app/data/prices/summary.json?lang=ar",
                headers={"Content-Encoding": "gzip"},
            ),
        ):
            s_out = fetch_qsmind_summary(lang="ar")
            self.assertEqual(s_out["status"], "ok")
            self.assertEqual(s_out["canonical_url"], "https://qsmind.app/ar/prices")
            self.assertEqual(s_out["countries"][0]["exchange_rate"]["source_url"], "https://qsmind.app/ar/prices/qatar")

        with mock.patch(
            "urllib.request.urlopen",
            return_value=_FakeHTTPResponse(
                gz_summary,
                url="https://qsmind.app/data/prices/summary.json?lang=ar",
                headers={"Content-Encoding": "gzip"},
            ),
        ):
            fx_qar = fetch_qsmind_fx_rate("QAR", lang="ar")
            self.assertEqual(fx_qar["status"], "ok")
            self.assertEqual(fx_qar["rate"], 3.64)
            self.assertEqual(fx_qar["source_url"], "https://qsmind.app/ar/prices/qatar")

        # 2. Bounded search.json: gzip, required query, max limit 15, type labor->labour, ksa->saudi, dynamic ex_vat
        search_payload = {
            "query": "rebar",
            "country": {"id": "egypt", "currency": "EGP"},
            "last_update": "2026-12-23",
            "limit": 10,
            "max_limit": 15,
            "ex_vat": True,
            "urls": {"en": "https://qsmind.app/en/prices/egypt", "ar": "https://qsmind.app/ar/prices/egypt"},
            "exchange_rate": {
                "rate_date": "2026-12-22",
                "local_per_usd": "53.8891",
                "source_url": "https://qsmind.app/en/prices/egypt",
                "urls": {"en": "https://qsmind.app/en/prices/egypt", "ar": "https://qsmind.app/ar/prices/egypt"},
            },
            "items": [
                {
                    "id": "u1",
                    "slug": "rebar-16mm",
                    "category": "steel-rebar",
                    "item_type": "material",
                    "name": {"en": "Steel Rebar 16mm", "ar": "حَدِيد تَسْلِيح ١٦ مم"},
                    "spec": {"en": "B500DWR", "ar": "حديد تسليح أملس ومشرشر"},
                    "unit": {"en": "ton", "ar": "طن"},
                    "price": "31666.67",
                    "price_date": "2026-12-23",
                    "source_url": "https://qsmind.app/en/prices/egypt/steel-rebar#row-u1",
                    "urls": {
                        "en": "https://qsmind.app/en/prices/egypt/steel-rebar#row-u1",
                        "ar": "https://qsmind.app/ar/prices/egypt/steel-rebar#row-u1",
                    },
                },
                {
                    "id": "u2",
                    "slug": "steel-fixer-crew",
                    "category": "site-workmanship",
                    "item_type": "labour",
                    "ex_vat": False,
                    "name": {"en": "Steel Fixer Crew", "ar": "مصنعية حدادة مسلحة"},
                    "spec": {"en": "Daily rate", "ar": "يومية"},
                    "unit": {"en": "day", "ar": "يوم"},
                    "price": "950.00",
                    "price_date": "2026-12-22",
                    "urls": {
                        "en": "https://qsmind.app/en/prices/egypt/site-workmanship#row-u2",
                        "ar": "https://qsmind.app/ar/prices/egypt/site-workmanship#row-u2",
                    },
                },
                {
                    "id": "u3",
                    "slug": "future-modular-unit",
                    "category": "prefab",
                    "item_type": "modular_prefab",
                    "name": {"en": "Future Modular Pod", "ar": "وحدة مسبقة الصنع"},
                    "spec": {"en": "Spec", "ar": "مواصفة"},
                    "unit": {"en": "unit", "ar": "وحدة"},
                    "price": "120000.00",
                    "price_date": "2026-12-23",
                    "urls": {"en": "https://qsmind.app/en/prices/egypt/prefab#row-u3"},
                },
            ],
        }
        gz_search = gzip.compress(json.dumps(search_payload).encode("utf-8"))
        seen_urls: list[str] = []

        def fake_search_open(req: urllib.request.Request, timeout: float = 12) -> _FakeHTTPResponse:
            seen_urls.append(req.full_url)
            return _FakeHTTPResponse(
                gz_search,
                url=req.full_url,
                headers={"Content-Encoding": "gzip"},
            )

        with mock.patch("urllib.request.urlopen", side_effect=fake_search_open):
            # Server-ranked synonym hits are preserved (never locally dropped); Arabic URLs preferred
            p_ar = fetch_qsmind_prices("eg", query="حديد تسليح", lang="ar", limit=10)
            self.assertEqual(p_ar["status"], "ok")
            self.assertEqual(p_ar["returned_count"], 3)
            parsed_q = urllib.parse.parse_qs(urllib.parse.urlparse(seen_urls[-1]).query)
            self.assertEqual(urllib.parse.urlparse(seen_urls[-1]).path, "/data/prices/search.json")
            self.assertEqual(parsed_q["country"], ["egypt"])
            self.assertEqual(parsed_q["query"], ["حديد تسليح"])
            self.assertEqual(parsed_q["lang"], ["ar"])
            self.assertEqual(parsed_q["limit"], ["10"])

            by_id = {it["id"]: it for it in p_ar["items"]}
            self.assertEqual(by_id["u1"]["source_url"], "https://qsmind.app/ar/prices/egypt/steel-rebar#row-u1")
            self.assertEqual(by_id["u1"]["ex_vat"], True)
            self.assertEqual(by_id["u1"]["recommended_price_tax_basis"], "ex_vat")
            self.assertEqual(by_id["u1"]["costanatomy_category"], "material")
            # Item-level ex_vat=False overrides board ex_vat=True dynamically!
            self.assertEqual(by_id["u2"]["ex_vat"], False)
            self.assertEqual(by_id["u2"]["recommended_price_tax_basis"], "vat_inclusive")
            self.assertEqual(by_id["u2"]["costanatomy_category"], "labor")
            # Unknown future item_type safely falls back to 'other'
            self.assertEqual(by_id["u3"]["costanatomy_category"], "other")

            # ksa alias -> saudi, item_type='labor' -> type='labour', category passed through
            p_ksa = fetch_qsmind_prices(
                "ksa",
                query="carpenter",
                lang="en",
                limit=5,
                item_type="labor",
                category="site-workmanship",
            )
            self.assertEqual(p_ksa["status"], "ok")
            self.assertEqual(p_ksa["item_type"], "labour")
            parsed_ksa = urllib.parse.parse_qs(urllib.parse.urlparse(seen_urls[-1]).query)
            self.assertEqual(parsed_ksa["country"], ["saudi"])
            self.assertEqual(parsed_ksa["type"], ["labour"])
            self.assertEqual(parsed_ksa["category"], ["site-workmanship"])

        # Validation: query required, limit capped at 15, invalid item_type rejected
        self.assertEqual(fetch_qsmind_prices("egypt", query="")["status"], "error")
        self.assertEqual(fetch_qsmind_prices("egypt", query="   ")["status"], "error")
        self.assertEqual(fetch_qsmind_prices("egypt", query="---")["status"], "error")
        self.assertEqual(fetch_qsmind_prices("egypt", query="a" * 201)["status"], "error")
        self.assertEqual(fetch_qsmind_prices("egypt", query="rebar", limit=QSMIND_PRICES_SEARCH_MAX_LIMIT + 1)["status"], "error")
        self.assertEqual(fetch_qsmind_prices("egypt", query="rebar", limit=0)["status"], "error")
        self.assertEqual(fetch_qsmind_prices("egypt", query="rebar", item_type="invalid_kind")["status"], "error")

        # 3. History & Directory connectors
        hist_body = json.dumps(
            {
                "item_id": "u1",
                "currency": "EGP",
                "ex_vat": True,
                "urls": {"en": "https://qsmind.app/en/prices/egypt#row-u1", "ar": "https://qsmind.app/ar/prices/egypt#row-u1"},
                "history": [{"date": "2026-12-23", "price": "31666.67"}],
            }
        ).encode("utf-8")
        with mock.patch(
            "urllib.request.urlopen",
            return_value=_FakeHTTPResponse(hist_body, url="https://qsmind.app/data/prices/items/u1/history.json?lang=ar"),
        ):
            h_out = fetch_qsmind_history("u1", lang="ar")
            self.assertEqual(h_out["status"], "ok")
            self.assertEqual(h_out["source_url"], "https://qsmind.app/ar/prices/egypt#row-u1")
            self.assertEqual(h_out["recommended_price_tax_basis"], "ex_vat")
        self.assertEqual(fetch_qsmind_history("../etc/passwd")["status"], "error")

        dir_body = json.dumps(
            {
                "query": "concrete",
                "country": "egypt",
                "lang": "ar",
                "urls": {"en": "https://qsmind.app/en/dir/egypt", "ar": "https://qsmind.app/ar/dir/egypt"},
                "hits": [
                    {
                        "score": 1.0,
                        "company": {
                            "slug": "acme-rmc",
                            "source_url": "https://qsmind.app/en/dir/company/acme-rmc",
                            "urls": {
                                "en": "https://qsmind.app/en/dir/company/acme-rmc",
                                "ar": "https://qsmind.app/ar/dir/company/acme-rmc",
                            },
                        },
                    }
                ],
            }
        ).encode("utf-8")
        with mock.patch(
            "urllib.request.urlopen",
            return_value=_FakeHTTPResponse(dir_body, url="https://qsmind.app/data/dir/search.json?q=concrete&lang=ar&limit=5&country=egypt"),
        ):
            d_out = fetch_qsmind_dir("concrete", country="eg", lang="ar", limit=5)
            self.assertEqual(d_out["status"], "ok")
            self.assertEqual(d_out["hits"][0]["company"]["source_url"], "https://qsmind.app/ar/dir/company/acme-rmc")

    def test_qsmind_security_gzip_bomb_fallbacks_and_cli(self) -> None:
        # SSRF blocking on COSTANATOMY_QSMIND_BASE_URL (non-loopback HTTP & credentials rejected; loopback HTTP allowed)
        for bad_base in (
            "http://169.254.169.254",
            "http://qsmind.app",
            "https://user:pass@qsmind.app",
            "ftp://qsmind.app",
        ):
            with mock.patch.dict(os.environ, {"COSTANATOMY_QSMIND_BASE_URL": bad_base}):
                res = fetch_qsmind_summary()
                self.assertEqual(res["status"], "error", f"Failed to block unsafe base URL {bad_base!r}")

        # Loopback redirect handler blocks cross-host redirects
        lb_handler = _SameOriginLoopbackRedirectHandler()
        lb_req = urllib.request.Request("http://127.0.0.1:8765/data/prices/summary.json")
        with self.assertRaises(urllib.error.URLError):
            lb_handler.redirect_request(lb_req, None, 302, "Found", {}, "http://169.254.169.254/latest/meta-data/")

        # Loopback HTTP base URL works for local testing
        loopback_body = json.dumps({"ex_vat": True, "countries": []}).encode("utf-8")
        with (
            mock.patch.dict(os.environ, {"COSTANATOMY_QSMIND_BASE_URL": "http://127.0.0.1:8765"}),
            mock.patch(
                "urllib.request.urlopen",
                return_value=_FakeHTTPResponse(loopback_body, url="http://127.0.0.1:8765/data/prices/summary.json?lang=en"),
            ),
        ):
            self.assertEqual(fetch_qsmind_summary()["status"], "ok")

        # Gzip bomb (> MAX_QSMIND_RESPONSE_BYTES uncompressed from tiny compressed body) blocked safely
        bomb = gzip.compress(b"a" * (MAX_QSMIND_RESPONSE_BYTES + 1024))
        self.assertLess(len(bomb), 100_000)
        with mock.patch(
            "urllib.request.urlopen",
            return_value=_FakeHTTPResponse(
                bomb,
                url="https://qsmind.app/data/prices/search.json?country=egypt&lang=en&limit=15&query=cement",
                headers={"Content-Encoding": "gzip"},
            ),
        ):
            res_bomb = fetch_qsmind_prices("egypt", query="cement")
            self.assertEqual(res_bomb["status"], "error")
            self.assertIn("safety limit", res_bomb["error"].lower())

        # HTTP 404 -> unavailable + canonical fallback_url; URLError -> offline + fallback_url
        err_404 = urllib.error.HTTPError(
            "https://qsmind.app/data/prices/search.json?country=mars&lang=en&limit=15&query=cement",
            404,
            "Not Found",
            hdrs=None,  # type: ignore[arg-type]
            fp=None,
        )
        with mock.patch("urllib.request.urlopen", side_effect=err_404):
            res_404 = fetch_qsmind_prices("mars", query="cement")
            self.assertEqual(res_404["status"], "unavailable")
            self.assertEqual(res_404["http_status"], 404)
            self.assertEqual(res_404["fallback_url"], "https://qsmind.app/en/prices/mars")

        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
            res_off = fetch_qsmind_dir("rebar", country="sa")
            self.assertEqual(res_off["status"], "offline")
            self.assertEqual(res_off["fallback_url"], "https://qsmind.app/en/dir/saudi")

        # CLI qsmind subcommands exit codes: 0 on ok, 1 on unavailable/offline, 2 on error
        with mock.patch("costanatomy.__main__.fetch_qsmind_summary", return_value={"status": "ok", "countries": []}):
            out_s = io.StringIO()
            with mock.patch("sys.stdout", out_s):
                self.assertEqual(cli_main(["qsmind", "summary"]), 0)
            self.assertEqual(json.loads(out_s.getvalue())["status"], "ok")

        with mock.patch(
            "costanatomy.__main__.fetch_qsmind_prices",
            return_value={"status": "unavailable", "fallback_url": "https://qsmind.app/en/prices/egypt"},
        ) as m_prices:
            err_s = io.StringIO()
            with mock.patch("sys.stderr", err_s):
                self.assertEqual(
                    cli_main(["qsmind", "prices", "--country", "ksa", "--query", "cement", "--type", "labor", "--limit", "5"]),
                    1,
                )
            self.assertEqual(json.loads(err_s.getvalue())["fallback_url"], "https://qsmind.app/en/prices/egypt")
            m_prices.assert_called_once_with(
                country="ksa",
                query="cement",
                lang="en",
                limit=5,
                item_type="labor",
                category=None,
                use_cache=True,
            )

        err_bad_id = io.StringIO()
        with mock.patch("sys.stderr", err_bad_id):
            self.assertEqual(cli_main(["qsmind", "history", "--id", "../bad"]), 2)
        self.assertEqual(json.loads(err_bad_id.getvalue())["status"], "error")

    def test_qsmind_price_stats_by_unit_range_mean_and_eg_unit_synonyms(self) -> None:
        # Verify EG & bilingual unit normalization keeps distinct pack sizes separate while unifying true synonyms
        self.assertEqual(_normalize_market_unit_key({"en": "tonne", "ar": "طن"}), "ton")
        self.assertEqual(_normalize_market_unit_key({"ar": "طن"}), "ton")
        self.assertEqual(_normalize_market_unit_key("CBM"), "m3")
        self.assertEqual(_normalize_market_unit_key("متر مسطح"), "m2")
        self.assertEqual(_normalize_market_unit_key("1000 blocks"), "1000 bricks")
        self.assertEqual(_normalize_market_unit_key("ألف طوبة"), "1000 bricks")
        self.assertEqual(_normalize_market_unit_key("bag (25 kg)"), "bag 25 kg")
        self.assertEqual(_normalize_market_unit_key("25 kg bag"), "bag 25 kg")
        self.assertEqual(_normalize_market_unit_key("شيكارة 25 كجم"), "bag 25 kg")
        self.assertEqual(_normalize_market_unit_key("bag (20 kg)"), "bag 20 kg")
        self.assertNotEqual(_normalize_market_unit_key("bag (20 kg)"), _normalize_market_unit_key("bag (25 kg)"))

        board = {
            "country": {"id": "egypt", "currency": "EGP"},
            "last_update": "2026-12-23",
            "ex_vat": True,
            "urls": {"en": "https://qsmind.app/en/prices/egypt"},
            "items": [
                {"id": "c1", "slug": "cement-1", "category": "cement-gypsum", "item_type": "material", "name": {"en": "Cement 1"}, "unit": {"en": "ton"}, "price": "3400.0", "price_date": "2026-12-23"},
                {"id": "c2", "slug": "cement-2", "category": "cement-gypsum", "item_type": "material", "name": {"en": "Cement 2"}, "unit": {"en": "tonne"}, "price": "3450.0", "price_date": "2026-12-23"},
                {"id": "c3", "slug": "cement-3", "category": "cement-gypsum", "item_type": "material", "name": {"en": "Cement 3"}, "unit": {"ar": "طن"}, "price": "3500.0", "price_date": "2026-12-23"},
                {"id": "c4", "slug": "cement-4", "category": "cement-gypsum", "item_type": "material", "name": {"en": "Cement 4"}, "unit": {"en": "metric ton"}, "price": "3550.0", "price_date": "2026-12-23"},
                {"id": "c5", "slug": "cement-5", "category": "cement-gypsum", "item_type": "material", "name": {"en": "Cement 5"}, "unit": {"en": "MT"}, "price": "3600.0", "price_date": "2026-12-23"},
                {"id": "c6", "slug": "cement-6", "category": "cement-gypsum", "item_type": "material", "name": {"en": "Cement 6"}, "unit": {"en": "ton"}, "price": "25000.0", "price_date": "2026-12-23"},
            ],
        }
        gz = gzip.compress(json.dumps(board).encode("utf-8"))
        with mock.patch(
            "urllib.request.urlopen",
            return_value=_FakeHTTPResponse(
                gz,
                url="https://qsmind.app/data/prices/search.json?country=egypt&lang=en&limit=15&query=cement",
                headers={"Content-Encoding": "gzip"},
            ),
        ):
            out = fetch_qsmind_prices("egypt", query="cement", lang="en", limit=15)
            self.assertEqual(out["status"], "ok")
            stats = out["price_stats_by_unit"]["ton"]
            self.assertEqual(stats["outliers_removed"], 1)
            self.assertEqual(stats["sample_count"], 5)
            self.assertEqual(stats["low"], 3400.0)
            self.assertEqual(stats["high"], 3600.0)
            self.assertEqual(stats["mean"], 3500.0)

    def test_qsmind_api_key_x_api_key_header_isolation_and_injection_guard(self) -> None:
        # Control characters in API key are rejected before network I/O
        for bad_key in ("abc\r\nX-Injected: 1", "abc\ndef", "abc\x00def"):
            res_bad = fetch_qsmind_prices("egypt", query="rebar", api_key=bad_key)
            self.assertEqual(res_bad["status"], "error")
            self.assertNotIn("abc", res_bad["error"])

        board_anon = {
            "country": {"id": "egypt", "currency": "EGP"},
            "ex_vat": True,
            "items": [{"id": "anon1", "name": {"en": "Anon Item"}, "unit": {"en": "ton"}, "price": "1000"}],
        }
        board_key = {
            "country": {"id": "egypt", "currency": "EGP"},
            "ex_vat": True,
            "items": [{"id": "key1", "name": {"en": "Keyed Item"}, "unit": {"en": "ton"}, "price": "1100"}],
        }
        seen_headers: list[str | None] = []

        def fake_auth_open(req: urllib.request.Request, timeout: float = 12) -> _FakeHTTPResponse:
            hdr = req.get_header("X-api-key")
            seen_headers.append(hdr)
            body = json.dumps(board_key if hdr else board_anon).encode("utf-8")
            return _FakeHTTPResponse(body, url=req.full_url)

        with tempfile.TemporaryDirectory() as tmp_dir:
            with (
                mock.patch.dict(os.environ, {"COSTANATOMY_QSMIND_CACHE_DIR": tmp_dir, "COSTANATOMY_QSMIND_CACHE_TTL": "900"}),
                mock.patch("urllib.request.urlopen", side_effect=fake_auth_open),
            ):
                os.environ.pop("COSTANATOMY_QSMIND_API_KEY", None)
                r_anon = fetch_qsmind_prices("egypt", query="rebar")
                self.assertEqual(r_anon["status"], "ok")
                self.assertEqual(r_anon["items"][0]["id"], "anon1")
                self.assertIsNone(seen_headers[-1])

                # Env var COSTANATOMY_QSMIND_API_KEY attaches X-API-Key and uses distinct cache file
                with mock.patch.dict(os.environ, {"COSTANATOMY_QSMIND_API_KEY": "secret-local-token-xyz"}):
                    r_env = fetch_qsmind_prices("egypt", query="rebar")
                    self.assertEqual(r_env["status"], "ok")
                    self.assertEqual(r_env["items"][0]["id"], "key1")
                    self.assertEqual(seen_headers[-1], "secret-local-token-xyz")
                    # Secret never appears in response JSON or cache filenames
                    self.assertNotIn("secret-local-token-xyz", json.dumps(r_env))
                    for fpath in Path(tmp_dir).iterdir():
                        self.assertNotIn("secret-local-token-xyz", fpath.name)

                # Two separate cache entries exist (anon vs keyed)
                self.assertEqual(len(list(Path(tmp_dir).glob("*.json.gz"))), 2)

    def test_qsmind_circuit_breaker_only_on_public_preview_ended_and_half_open_recovery(self) -> None:
        def make_http_err(url: str, code: int, body: bytes, gzipped: bool = False, hdrs: dict[str, str] | None = None) -> urllib.error.HTTPError:
            payload = gzip.compress(body) if gzipped else body
            h = dict(hdrs or {})
            if gzipped:
                h["Content-Encoding"] = "gzip"
            return urllib.error.HTTPError(url, code, f"HTTP {code}", hdrs=h, fp=io.BytesIO(payload))  # type: ignore[arg-type]

        url = "https://qsmind.app/data/prices/search.json?country=egypt&lang=en&limit=15&query=cement"

        # 1. Transient errors (429, 401, 502 HTML, 403 non-public_preview_ended) MUST NOT trip circuit breaker
        transient_errs = [
            make_http_err(url, 429, b'{"error":"rate_limited"}', hdrs={"Retry-After": "30"}),
            make_http_err(url, 401, b'{"error":"invalid_api_key"}'),
            make_http_err(url, 502, b"<html><body>502 Bad Gateway</body></html>"),
            make_http_err(url, 403, b'{"error":"bulk_feed_closed"}'),
        ]
        for err in transient_errs:
            with mock.patch("urllib.request.urlopen", side_effect=err) as m_open:
                r1 = fetch_qsmind_prices("egypt", query="cement")
                self.assertEqual(r1["status"], "unavailable")
                self.assertTrue(r1.get("transient"))
                self.assertNotIn("circuit_open", r1)
                self.assertIn("fallback_url", r1)
                self.assertEqual(m_open.call_count, 1)
            # Immediate retry still hits network (circuit stayed closed)
            with mock.patch("urllib.request.urlopen", return_value=_FakeHTTPResponse(b'{"items":[]}', url=url)) as m_ok:
                r2 = fetch_qsmind_prices("egypt", query="cement")
                self.assertEqual(r2["status"], "ok")
                self.assertEqual(m_ok.call_count, 1)

        # 2. 403 {"error":"public_preview_ended"} (even gzipped) trips 1h circuit breaker with silent fallback & NO fallback_url
        base_t = 1_800_000_000.0
        err_preview_ended = make_http_err(url, 403, b'{"error":"public_preview_ended"}', gzipped=True)
        with (
            mock.patch("costanatomy.connectors.time.time", return_value=base_t),
            mock.patch("urllib.request.urlopen", side_effect=err_preview_ended) as m_trip,
        ):
            r_trip = fetch_qsmind_prices("egypt", query="cement")
            self.assertEqual(r_trip["status"], "unavailable")
            self.assertTrue(r_trip.get("circuit_open"))
            self.assertTrue(r_trip.get("silent_fallback"))
            self.assertEqual(r_trip.get("reason"), "public_preview_ended")
            self.assertNotIn("fallback_url", r_trip)
            self.assertEqual(m_trip.call_count, 1)

        # 3. Within 1h window (e.g. +1800s), subsequent calls short-circuit with zero network calls & NO fallback_url
        with (
            mock.patch("costanatomy.connectors.time.time", return_value=base_t + 1800.0),
            mock.patch("urllib.request.urlopen", side_effect=AssertionError("Network must not be called while circuit is open")),
        ):
            r_short = fetch_qsmind_prices("egypt", query="rebar")
            self.assertEqual(r_short["status"], "unavailable")
            self.assertTrue(r_short.get("circuit_open"))
            self.assertTrue(r_short.get("silent_fallback"))
            self.assertNotIn("fallback_url", r_short)
            self.assertGreater(r_short.get("retry_after_seconds", 0), 0)

        # 4. Keyed call (COSTANATOMY_QSMIND_API_KEY) uses separate auth scope and is NOT blocked by anonymous trip
        with (
            mock.patch("costanatomy.connectors.time.time", return_value=base_t + 1800.0),
            mock.patch("urllib.request.urlopen", return_value=_FakeHTTPResponse(b'{"items":[]}', url=url)) as m_keyed,
        ):
            r_keyed = fetch_qsmind_prices("egypt", query="cement", api_key="personal-key-1")
            self.assertEqual(r_keyed["status"], "ok")
            self.assertEqual(m_keyed.call_count, 1)

        # 5. After 1h cooldown (>= 3600s), half-open probe fires and closes circuit upon 200 OK
        with (
            mock.patch("costanatomy.connectors.time.time", return_value=base_t + QSMIND_CIRCUIT_COOLDOWN_SECONDS + 5.0),
            mock.patch("urllib.request.urlopen", return_value=_FakeHTTPResponse(b'{"items":[]}', url=url)) as m_probe,
        ):
            r_probe = fetch_qsmind_prices("egypt", query="cement")
            self.assertEqual(r_probe["status"], "ok")
            self.assertEqual(m_probe.call_count, 1)

        # 6. Circuit is now CLOSED -> immediate call succeeds normally
        with (
            mock.patch("costanatomy.connectors.time.time", return_value=base_t + QSMIND_CIRCUIT_COOLDOWN_SECONDS + 10.0),
            mock.patch("urllib.request.urlopen", return_value=_FakeHTTPResponse(b'{"items":[]}', url=url)) as m_after,
        ):
            r_after = fetch_qsmind_prices("egypt", query="cement")
            self.assertEqual(r_after["status"], "ok")
            self.assertEqual(m_after.call_count, 1)

    def test_qsmind_disk_cache_hit_ttl_bypass_and_corrupt_recovery(self) -> None:
        board = {
            "country": {"id": "egypt", "currency": "EGP"},
            "last_update": "2026-12-23",
            "ex_vat": True,
            "urls": {"en": "https://qsmind.app/en/prices/egypt"},
            "items": [
                {
                    "id": "c1",
                    "slug": "cement-opc",
                    "category": "cement-gypsum",
                    "item_type": "material",
                    "name": {"en": "OPC Cement 42.5"},
                    "unit": {"en": "ton"},
                    "price": "3400.00",
                    "price_date": "2026-12-23",
                }
            ],
        }
        gz = gzip.compress(json.dumps(board).encode("utf-8"))

        def fake_open(req: urllib.request.Request, **_kwargs: object) -> _FakeHTTPResponse:
            return _FakeHTTPResponse(
                gz,
                url=req.full_url,
                headers={"Content-Encoding": "gzip"},
            )

        with tempfile.TemporaryDirectory() as tmp_dir:
            env = {
                "COSTANATOMY_QSMIND_CACHE_DIR": tmp_dir,
                "COSTANATOMY_QSMIND_CACHE_TTL": "900",
            }
            with mock.patch.dict(os.environ, env), mock.patch("urllib.request.urlopen", side_effect=fake_open) as m_open:
                # 1st call populates cache
                r1 = fetch_qsmind_prices("egypt", query="cement", lang="en")
                self.assertEqual(r1["status"], "ok")
                self.assertEqual(m_open.call_count, 1)
                cached_files = list(Path(tmp_dir).glob("*.json.gz"))
                self.assertEqual(len(cached_files), 1)

                # 2nd call hits disk cache (no additional HTTP call)
                r2 = fetch_qsmind_prices("egypt", query="cement", lang="en")
                self.assertEqual(r2["status"], "ok")
                self.assertEqual(r2["items"][0]["id"], "c1")
                self.assertEqual(m_open.call_count, 1)

                # Explicit use_cache=False bypasses cache
                r3 = fetch_qsmind_prices("egypt", query="cement", lang="en", use_cache=False)
                self.assertEqual(r3["status"], "ok")
                self.assertEqual(m_open.call_count, 2)

                # CLI --no-cache passes use_cache=False through
                out_cli = io.StringIO()
                with mock.patch("sys.stdout", out_cli):
                    rc = cli_main(["qsmind", "prices", "--country", "egypt", "--query", "cement", "--no-cache"])
                self.assertEqual(rc, 0)
                self.assertEqual(m_open.call_count, 3)

                # Corrupt cache file recovers gracefully by refetching live
                cached_files[0].write_bytes(b"not-valid-gzip-bytes")
                r4 = fetch_qsmind_prices("egypt", query="cement", lang="en")
                self.assertEqual(r4["status"], "ok")
                self.assertEqual(m_open.call_count, 4)

                # Expired TTL triggers fresh fetch
                old_ts = cached_files[0].stat().st_mtime - 1200
                os.utime(cached_files[0], (old_ts, old_ts))
                r5 = fetch_qsmind_prices("egypt", query="cement", lang="en")
                self.assertEqual(r5["status"], "ok")
                self.assertEqual(m_open.call_count, 5)

    def test_xhigh_audit_ssrf_cache_iqr_arabic_units_and_cli_validation(self) -> None:
        from costanatomy import connectors

        # 1. HTTPS SSRF IPv4 metadata / private / IPv6-mapped IPv4 loopback blocked
        for bad_url in ("https://169.254.169.254", "https://[::ffff:127.0.0.1]:8443", "https://10.0.0.1"):
            with mock.patch.dict(os.environ, {"COSTANATOMY_QSMIND_BASE_URL": bad_url}):
                _, _, _, err = connectors._resolve_qsmind_base_url()
                self.assertIsNotNone(err, f"SSRF URL should be rejected: {bad_url}")

        # 2. Non-ASCII API key rejected; javascript: URL blocked in _pick_localized_url
        _, key_err = connectors._resolve_qsmind_api_key("مفتاح-سري")
        self.assertIsNotNone(key_err)
        self.assertEqual(connectors._pick_localized_url({"urls": {"en": "javascript:alert(1)"}}, "en"), "")
        self.assertEqual(connectors._pick_localized_url({"urls": {"en": "https://qsmind.app/en/prices/egypt"}}, "en"), "https://qsmind.app/en/prices/egypt")

        # 3. Arabic-Indic digits unit normalization and n=4 outlier removal
        self.assertEqual(_normalize_market_unit_key("شيكارة ٢٥ كجم"), "bag 25 kg")
        stats = connectors._compute_unit_price_stats(
            [{"unit": "ton", "price": p} for p in (3400.0, 3500.0, 3600.0, 50000.0)]
        )
        self.assertGreaterEqual(stats["ton"]["outliers_removed"], 1)
        self.assertLess(stats["ton"]["mean"], 4000.0)

        # 4. Corrupt deflate stream does not raise uncaught zlib.error (returns ValueError/OSError or error tuple)
        corrupt_gz = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x03\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff"
        fake_resp = _FakeHTTPResponse(
            corrupt_gz,
            url="https://qsmind.app/data/prices/summary.json",
            headers={"Content-Encoding": "gzip"},
        )
        try:
            parsed_bad, err_bad = connectors._read_bounded_json_response(
                fake_resp, "https://qsmind.app/data/prices/summary.json", "https", "qsmind.app", 1024
            )
            self.assertIsNone(parsed_bad)
            self.assertIsNotNone(err_bad)
        except (ValueError, OSError):
            pass

        # 5. CLI rejects invalid --base currency cleanly with exit code 2
        out_cli = io.StringIO()
        err_cli = io.StringIO()
        with mock.patch("sys.stdout", out_cli), mock.patch("sys.stderr", err_cli):
            rc = cli_main(["fx", "--base", "BAD$CUR", "--target", "EGP"])
        self.assertEqual(rc, 2)

    def test_qsmind_6_pricing_bases_non_contamination_hmac_and_trial_routing(self) -> None:
        from costanatomy import connectors

        # 1. All 6 public pricing_basis values normalize cleanly and reject invalid basis
        expected_bases = (
            "material_supply",
            "labour_only",
            "supply_and_install",
            "equipment_rental",
            "equipment_purchase",
            "site_works",
        )
        self.assertEqual(connectors.VALID_QSMIND_PRICING_BASES, expected_bases)
        for pb in expected_bases:
            norm, err = connectors._normalize_qsmind_pricing_basis(pb)
            self.assertIsNone(err)
            self.assertEqual(norm, pb)
        self.assertEqual(connectors._normalize_qsmind_pricing_basis("labor_only")[0], "labour_only")
        self.assertEqual(connectors._normalize_qsmind_pricing_basis("supply-and-install")[0], "supply_and_install")
        self.assertIsNotNone(connectors._normalize_qsmind_pricing_basis("unknown_basis")[1])

        # 2. Strictly separate (pricing_basis, unit) stats: material_supply NEVER contaminates supply_and_install,
        # and equipment_purchase is NEVER dropped when mixed with equipment_rental on the same unit.
        mixed_board = {
            "country": {"id": "egypt", "currency": "EGP"},
            "last_update": "2027-01-01",
            "ex_vat": True,
            "urls": {"en": "https://qsmind.app/en/prices/egypt"},
            "items": [
                {
                    "id": "ms1",
                    "category": "waterproofing-chemicals",
                    "item_type": "material",
                    "pricing_basis": "material_supply",
                    "name": {"en": "Membrane Roll Supply A"},
                    "unit": {"en": "m2"},
                    "price": "140.00",
                },
                {
                    "id": "ms2",
                    "category": "waterproofing-chemicals",
                    "item_type": "material",
                    "pricing_basis": "material_supply",
                    "name": {"en": "Membrane Roll Supply B"},
                    "unit": {"ar": "متر مسطح"},
                    "price": "160.00",
                },
                {
                    "id": "si1",
                    "category": "waterproofing-chemicals",
                    "item_type": "material",
                    "pricing_basis": "supply_and_install",
                    "name": {"en": "Membrane Torch S&I A"},
                    "unit": {"en": "sqm"},
                    "price": "410.00",
                },
                {
                    "id": "si2",
                    "category": "waterproofing-chemicals",
                    "item_type": "labour",
                    "pricing_basis": "supply_and_install",
                    "name": {"en": "Membrane Torch S&I B"},
                    "unit": {"en": "m2"},
                    "price": "450.00",
                },
                {
                    "id": "er1",
                    "category": "equipment-rental",
                    "item_type": "equipment",
                    "pricing_basis": "equipment_rental",
                    "name": {"en": "Vibrator Rental"},
                    "unit": {"en": "piece"},
                    "price": "350.00",
                },
                {
                    "id": "ep1",
                    "category": "equipment-rental",
                    "item_type": "equipment",
                    "pricing_basis": "equipment_purchase",
                    "name": {"en": "Vibrator Purchase"},
                    "unit": {"en": "pcs"},
                    "price": "18500.00",
                },
                {
                    "id": "sw1",
                    "category": "site-workmanship",
                    "item_type": "labour",
                    "pricing_basis": "site_works",
                    "name": {"en": "Interlock Site Works"},
                    "unit": {"en": "m2"},
                    "price": "320.00",
                },
            ],
        }
        seen_urls: list[str] = []

        def fake_mixed_open(req: urllib.request.Request, timeout: float = 12) -> _FakeHTTPResponse:
            seen_urls.append(req.full_url)
            return _FakeHTTPResponse(json.dumps(mixed_board).encode("utf-8"), url=req.full_url)

        with mock.patch("urllib.request.urlopen", side_effect=fake_mixed_open):
            res_mix = fetch_qsmind_prices("egypt", query="membrane", pricing_basis="equipment_purchase")
            self.assertEqual(res_mix["status"], "ok")
            q_params = urllib.parse.parse_qs(urllib.parse.urlparse(seen_urls[-1]).query)
            self.assertEqual(q_params["pricing_basis"], ["equipment_purchase"])
            self.assertNotIn("type", q_params)

            by_basis = res_mix["price_stats_by_basis_and_unit"]
            self.assertEqual(by_basis["material_supply"]["m2"]["mean"], 150.0)
            self.assertEqual(by_basis["supply_and_install"]["m2"]["mean"], 430.0)
            self.assertEqual(by_basis["site_works"]["m2"]["mean"], 320.0)
            self.assertEqual(by_basis["equipment_rental"]["piece"]["mean"], 350.0)
            self.assertEqual(by_basis["equipment_purchase"]["piece"]["mean"], 18500.0)

            # Flattened price_stats_by_unit qualifies colliding units by basis so they NEVER pool together
            flat = res_mix["price_stats_by_unit"]
            self.assertNotIn("m2", flat)
            self.assertEqual(flat["material_supply:m2"]["mean"], 150.0)
            self.assertEqual(flat["supply_and_install:m2"]["mean"], 430.0)
            self.assertEqual(flat["site_works:m2"]["mean"], 320.0)
            self.assertEqual(flat["equipment_rental:piece"]["mean"], 350.0)
            self.assertEqual(flat["equipment_purchase:piece"]["mean"], 18500.0)

        # 3. HMAC X-End-User-Token (stdlib hmac) & zero-PII seat hashing
        tok1, terr1 = connectors.build_qsmind_end_user_token("seat_42", "hmac_secret_123", timestamp=1800000000)
        self.assertIsNone(terr1)
        assert tok1 is not None
        self.assertTrue(tok1.startswith("seat_42.1800000000."))
        # Email PII is automatically SHA-256 hashed before signing
        tok_pii, terr_pii = connectors.build_qsmind_end_user_token("eng@client.example.com", "hmac_secret_123", timestamp=1800000000)
        self.assertIsNone(terr_pii)
        assert tok_pii is not None
        self.assertNotIn("eng@", tok_pii)
        self.assertNotIn("client.example.com", tok_pii)
        self.assertTrue(tok_pii.startswith("u_"))

        # Missing END_USER_ID when SIGNING_SECRET is set fails explicitly
        with mock.patch.dict(os.environ, {"COSTANATOMY_QSMIND_SIGNING_SECRET": "sec_only"}, clear=False):
            os.environ.pop("COSTANATOMY_QSMIND_END_USER_ID", None)
            r_miss_uid = fetch_qsmind_summary()
            self.assertEqual(r_miss_uid["status"], "error")
            self.assertIn("COSTANATOMY_QSMIND_END_USER_ID", r_miss_uid["error"])

        captured_hdrs: dict[str, str | None] = {}

        def fake_hmac_open(req: urllib.request.Request, timeout: float = 12) -> _FakeHTTPResponse:
            captured_hdrs["api_key"] = req.get_header("X-api-key")
            captured_hdrs["token"] = req.get_header("X-end-user-token")
            return _FakeHTTPResponse(b'{"ex_vat":true,"countries":[]}', url=req.full_url)

        with (
            mock.patch.dict(
                os.environ,
                {
                    "COSTANATOMY_QSMIND_API_KEY": "qsm_live_abc123",
                    "COSTANATOMY_QSMIND_END_USER_ID": "seat_42",
                    "COSTANATOMY_QSMIND_SIGNING_SECRET": "hmac_secret_123",
                },
            ),
            mock.patch("urllib.request.urlopen", side_effect=fake_hmac_open),
        ):
            r_hmac = fetch_qsmind_summary()
            self.assertEqual(r_hmac["status"], "ok")
            self.assertEqual(captured_hdrs["api_key"], "qsm_live_abc123")
            self.assertIsNotNone(captured_hdrs["token"])
            assert captured_hdrs["token"] is not None
            self.assertTrue(captured_hdrs["token"].startswith("seat_42."))

        # 4. qsm_trl_* trial key routing to /api/v1/prices/trial & clear diagnostics on history/full endpoints
        trial_payload = {
            "ex_vat": True,
            "items": [
                {
                    "id": "tr1",
                    "country": "egypt",
                    "currency": "EGP",
                    "category": "steel-rebar",
                    "item_type": "material",
                    "pricing_basis": "material_supply",
                    "name": {"en": "Ezz Steel Rebar 16mm", "ar": "حديد عز 16 مم"},
                    "unit": {"en": "ton", "ar": "طن"},
                    "price": "32000.00",
                },
                {
                    "id": "tr2",
                    "country": "saudi",
                    "currency": "SAR",
                    "category": "equipment-rental",
                    "item_type": "equipment",
                    "pricing_basis": "equipment_purchase",
                    "name": {"en": "Plate Compactor Purchase"},
                    "unit": {"en": "piece"},
                    "price": "4200.00",
                },
            ],
        }
        seen_trial_paths: list[str] = []

        def fake_trial_open(req: urllib.request.Request, timeout: float = 12) -> _FakeHTTPResponse:
            seen_trial_paths.append(urllib.parse.urlparse(req.full_url).path)
            return _FakeHTTPResponse(json.dumps(trial_payload).encode("utf-8"), url=req.full_url)

        with (
            mock.patch.dict(os.environ, {"COSTANATOMY_QSMIND_API_KEY": "qsm_trl_eval7days"}),
            mock.patch("urllib.request.urlopen", side_effect=fake_trial_open),
        ):
            r_tr = fetch_qsmind_prices("egypt", query="rebar", pricing_basis="material_supply")
            self.assertEqual(r_tr["status"], "ok")
            self.assertEqual(seen_trial_paths[-1], "/api/v1/prices/trial")
            self.assertEqual(r_tr["tier"], "trial")
            self.assertEqual(r_tr["returned_count"], 1)
            self.assertEqual(r_tr["items"][0]["id"], "tr1")
            self.assertIn("/api/v1/prices/trial", r_tr["diagnostic"])

            # CLI qsmind trial subcommand
            out_tr_cli = io.StringIO()
            with mock.patch("sys.stdout", out_tr_cli):
                rc_tr = cli_main(["qsmind", "trial", "--country", "saudi", "--pricing-basis", "equipment_purchase"])
            self.assertEqual(rc_tr, 0)
            parsed_tr_cli = json.loads(out_tr_cli.getvalue())
            self.assertEqual(parsed_tr_cli["returned_count"], 1)
            self.assertEqual(parsed_tr_cli["items"][0]["id"], "tr2")

            # History endpoint with qsm_trl_* fails fast with clear api_key_trial_only diagnostic and zero secret leak
            r_hist_tr = fetch_qsmind_history("u1")
            self.assertEqual(r_hist_tr["status"], "error")
            self.assertEqual(r_hist_tr["error_code"], "api_key_trial_only")
            self.assertIn("/api/v1/prices/trial", r_hist_tr["diagnostic"])
            self.assertNotIn("qsm_trl_eval7days", json.dumps(r_hist_tr))


if __name__ == "__main__":
    unittest.main()


