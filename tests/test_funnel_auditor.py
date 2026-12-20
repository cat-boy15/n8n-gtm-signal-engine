"""Unit tests for the SSRF-guarded Evidence-Only funnel auditor."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from funnel_auditor import extract_funnel_signals, fetch_and_audit, is_safe_public_url


class TestFunnelAuditor(unittest.TestCase):
    def test_rich_b2b_saas_html(self) -> None:
        html = """
        <!doctype html>
        <html>
          <head>
            <title>Acme AI — Automated RevOps</title>
            <meta name="description" content="Automate outbound pipelines and CRM sync." />
            <script src="https://www.googletagmanager.com/gtag/js?id=G-123"></script>
            <script src="https://app.posthog.com/static/array.js"></script>
            <script src="https://widget.intercom.io/widget/abc"></script>
          </head>
          <body>
            <a href="/pricing">Pricing</a>
            <a href="https://calendly.com/acme/demo">Book a Demo</a>
            <a href="/contact">Contact Sales</a>
            <form action="/lead"><input name="email" /></form>
          </body>
        </html>
        """
        signals = extract_funnel_signals(html, url="https://acme.example")
        self.assertEqual(signals["page_title"], "Acme AI — Automated RevOps")
        self.assertEqual(signals["meta_description"], "Automate outbound pipelines and CRM sync.")
        self.assertTrue(signals["has_form"])
        self.assertTrue(signals["has_pricing_link"])
        self.assertEqual(signals["booking_tools"], ["Calendly"])
        self.assertEqual(signals["chat_widgets"], ["Intercom"])
        self.assertEqual(signals["analytics_pixels"], ["GA4/GTM", "PostHog"])
        self.assertGreaterEqual(len(signals["cta_links"]), 2)

    def test_sparse_html_no_false_positives(self) -> None:
        html = "<html><body><h1>Hello world</h1><p>Minimal static page.</p></body></html>"
        signals = extract_funnel_signals(html, url="https://minimal.example")
        self.assertIsNone(signals["page_title"])
        self.assertIsNone(signals["meta_description"])
        self.assertFalse(signals["has_form"])
        self.assertFalse(signals["has_pricing_link"])
        self.assertEqual(signals["booking_tools"], [])
        self.assertEqual(signals["chat_widgets"], [])
        self.assertEqual(signals["analytics_pixels"], [])
        self.assertEqual(signals["cta_links"], [])

    def test_ssrf_guard_blocks_internal_and_non_http_urls(self) -> None:
        blocked = [
            "http://127.0.0.1:5678",
            "http://localhost/admin",
            "http://169.254.169.254/latest/meta-data/",
            "http://192.168.1.1",
            "http://10.0.0.5",
            "http://172.16.0.10",
            "http://[::1]:8080",
            "file:///etc/passwd",
            "",
        ]
        for url in blocked:
            with self.subTest(url=url):
                self.assertFalse(is_safe_public_url(url))

    def test_ssrf_guard_allows_public_https(self) -> None:
        self.assertTrue(is_safe_public_url("https://example.com"))
        self.assertTrue(is_safe_public_url("https://jobs.ashbyhq.com/company"))

    def test_fetch_and_audit_rejects_blocked_url_without_network(self) -> None:
        res = fetch_and_audit("http://127.0.0.1:5678/api/v1/workflows")
        self.assertFalse(res["site_fetched"])
        self.assertEqual(res["fetch_error"], "blocked_or_invalid_url")


if __name__ == "__main__":
    unittest.main()
