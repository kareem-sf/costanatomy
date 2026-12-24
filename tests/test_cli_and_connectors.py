"""Pure-stdlib unit tests for costanatomy.__main__ CLI and costanatomy.connectors."""

from __future__ import annotations

import gzip
import http.client
import io
import json
import os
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
    MAX_QSMIND_RESPONSE_BYTES,
    USER_AGENT,
    _SameOriginLoopbackRedirectHandler,
    _StrictHTTPSRedirectHandler,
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

        # 2. Prices board: gzip, Arabic normalization, edge-cache urls[lang] defense, dynamic ex_vat, category mapping
        board_payload = {
            "country": {"id": "egypt", "currency": "EGP"},
            "last_update": "2026-12-23",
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
                    "category": "labour",
                    "item_type": "labour",
                    "ex_vat": False,
                    "name": {"en": "Steel Fixer Crew", "ar": "مصنعية حدادة مسلحة"},
                    "spec": {"en": "Daily rate", "ar": "يومية"},
                    "unit": {"en": "day", "ar": "يوم"},
                    "price": "950.00",
                    "price_date": "2026-12-22",
                    "urls": {
                        "en": "https://qsmind.app/en/prices/egypt/labour#row-u2",
                        "ar": "https://qsmind.app/ar/prices/egypt/labour#row-u2",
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
        gz_board = gzip.compress(json.dumps(board_payload).encode("utf-8"))
        with mock.patch(
            "urllib.request.urlopen",
            return_value=_FakeHTTPResponse(
                gz_board,
                url="https://qsmind.app/data/prices/egypt.json?lang=ar",
                headers={"Content-Encoding": "gzip"},
            ),
        ):
            # Arabic query without diacritics and with ة/ه variation matches diacritized Arabic item
            p_ar = fetch_qsmind_prices("eg", query="حديد تسليح", lang="ar", limit=10)
            self.assertEqual(p_ar["status"], "ok")
            self.assertEqual(p_ar["returned_count"], 1)
            item = p_ar["items"][0]
            self.assertEqual(item["source_url"], "https://qsmind.app/ar/prices/egypt/steel-rebar#row-u1")
            self.assertEqual(item["ex_vat"], True)
            self.assertEqual(item["recommended_price_tax_basis"], "ex_vat")
            self.assertEqual(item["costanatomy_category"], "material")

        with mock.patch(
            "urllib.request.urlopen",
            return_value=_FakeHTTPResponse(
                gz_board,
                url="https://qsmind.app/data/prices/egypt.json?lang=en",
                headers={"Content-Encoding": "gzip"},
            ),
        ):
            p_all = fetch_qsmind_prices("egypt", lang="en", limit=10)
            by_id = {it["id"]: it for it in p_all["items"]}
            # Item-level ex_vat=False overrides board ex_vat=True dynamically!
            self.assertEqual(by_id["u2"]["ex_vat"], False)
            self.assertEqual(by_id["u2"]["recommended_price_tax_basis"], "vat_inclusive")
            self.assertEqual(by_id["u2"]["costanatomy_category"], "labor")
            # Unknown future item_type safely falls back to 'other'
            self.assertEqual(by_id["u3"]["costanatomy_category"], "other")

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
                url="https://qsmind.app/data/prices/egypt.json?lang=en",
                headers={"Content-Encoding": "gzip"},
            ),
        ):
            res_bomb = fetch_qsmind_prices("egypt")
            self.assertEqual(res_bomb["status"], "error")
            self.assertIn("safety limit", res_bomb["error"].lower())

        # HTTP 404 -> unavailable + canonical fallback_url; URLError -> offline + fallback_url
        err_404 = urllib.error.HTTPError(
            "https://qsmind.app/data/prices/mars.json?lang=en",
            404,
            "Not Found",
            hdrs=None,  # type: ignore[arg-type]
            fp=None,
        )
        with mock.patch("urllib.request.urlopen", side_effect=err_404):
            res_404 = fetch_qsmind_prices("mars")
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
        ):
            err_s = io.StringIO()
            with mock.patch("sys.stderr", err_s):
                self.assertEqual(cli_main(["qsmind", "prices", "--country", "egypt"]), 1)
            self.assertEqual(json.loads(err_s.getvalue())["fallback_url"], "https://qsmind.app/en/prices/egypt")

        err_bad_id = io.StringIO()
        with mock.patch("sys.stderr", err_bad_id):
            self.assertEqual(cli_main(["qsmind", "history", "--id", "../bad"]), 2)
        self.assertEqual(json.loads(err_bad_id.getvalue())["status"], "error")

    def test_qsmind_price_stats_by_unit_range_mean_and_outlier_filter(self) -> None:
        board = {
            "country": {"id": "egypt", "currency": "EGP"},
            "last_update": "2026-12-23",
            "ex_vat": True,
            "urls": {"en": "https://qsmind.app/en/prices/egypt"},
            "items": [
                {"id": f"c{i}", "slug": f"cement-{i}", "category": "cement", "item_type": "material", "name": {"en": f"Cement Brand {i}"}, "unit": {"en": "ton"}, "price": str(p), "price_date": "2026-12-23"}
                for i, p in enumerate([3400.0, 3450.0, 3500.0, 3550.0, 3600.0, 25000.0], 1)
            ],
        }
        gz = gzip.compress(json.dumps(board).encode("utf-8"))
        with mock.patch(
            "urllib.request.urlopen",
            return_value=_FakeHTTPResponse(gz, url="https://qsmind.app/data/prices/egypt.json?lang=en", headers={"Content-Encoding": "gzip"}),
        ):
            out = fetch_qsmind_prices("egypt", query="cement", lang="en", limit=20)
            self.assertEqual(out["status"], "ok")
            stats = out["price_stats_by_unit"]["ton"]
            self.assertEqual(stats["outliers_removed"], 1)
            self.assertEqual(stats["sample_count"], 5)
            self.assertEqual(stats["low"], 3400.0)
            self.assertEqual(stats["high"], 3600.0)
            self.assertEqual(stats["mean"], 3500.0)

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
                    "category": "cement",
                    "item_type": "material",
                    "name": {"en": "OPC Cement 42.5"},
                    "unit": {"en": "ton"},
                    "price": "3400.00",
                    "price_date": "2026-12-23",
                }
            ],
        }
        gz = gzip.compress(json.dumps(board).encode("utf-8"))

        def fake_open(*_args: object, **_kwargs: object) -> _FakeHTTPResponse:
            return _FakeHTTPResponse(
                gz,
                url="https://qsmind.app/data/prices/egypt.json?lang=en",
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


if __name__ == "__main__":
    unittest.main()


