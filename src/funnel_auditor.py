"""SSRF-guarded, Evidence-Only HTML funnel auditor for B2B GTM workflows.

Stdlib-only (Python 3.10+). Inspects target landing pages deterministically so
downstream LLM scoring prompts only receive verified facts instead of guesses.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

_BOOKING_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Calendly", re.compile(r"calendly\.com", re.I)),
    ("Cal.com", re.compile(r"cal\.com", re.I)),
    ("HubSpot Meetings", re.compile(r"meetings\.hubspot\.com", re.I)),
    ("ChiliPiper", re.compile(r"chilipiper\.com", re.I)),
]

_CHAT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Intercom", re.compile(r"intercom\.io|widget\.intercom", re.I)),
    ("Crisp", re.compile(r"crisp\.chat", re.I)),
    ("Drift", re.compile(r"drift\.com|js\.driftt", re.I)),
    ("HubSpot Chat", re.compile(r"js\.hs-scripts\.com", re.I)),
    ("Zendesk", re.compile(r"zdassets\.com|zendesk", re.I)),
]

_PIXEL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("GA4/GTM", re.compile(r"googletagmanager\.com|gtag\(", re.I)),
    ("PostHog", re.compile(r"posthog\.com|app\.posthog", re.I)),
    ("Segment", re.compile(r"cdn\.segment\.com", re.I)),
    ("Meta Pixel", re.compile(r"connect\.facebook\.net|fbq\(", re.I)),
    ("LinkedIn Insight", re.compile(r"snap\.licdn\.com", re.I)),
    ("Plausible", re.compile(r"plausible\.io", re.I)),
    ("MS Clarity", re.compile(r"clarity\.ms", re.I)),
]

_TITLE_RE = re.compile(r"<title[^>]*>([\s\S]*?)</title>", re.I)
_META_DESC_RE = re.compile(
    r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']',
    re.I,
)
_FORM_RE = re.compile(r"<form\b", re.I)
_PRICING_RE = re.compile(r"\b(?:pricing|plans|tariffs)\b", re.I)
_CTA_LINK_RE = re.compile(
    r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>([^<]{2,50})</a>',
    re.I,
)
_CTA_KEYWORD_RE = re.compile(
    r"demo|start|trial|pricing|contact|sign\s*up|book|docs|api|try",
    re.I,
)

_BLOCKED_HOSTS = {"localhost", "localhost.localdomain", "metadata.google.internal"}


def is_safe_public_url(url: str) -> bool:
    """Return True only for http(s) URLs that do not target local/private hosts or IPs."""
    if not isinstance(url, str) or not url.strip():
        return False
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        return False
    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname or hostname in _BLOCKED_HOSTS or hostname.endswith(".local"):
        return False

    try:
        ip = ipaddress.ip_address(hostname)
    except ValueError:
        return "." in hostname

    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _detect(text: str, patterns: list[tuple[str, re.Pattern[str]]]) -> list[str]:
    return [name for name, pattern in patterns if pattern.search(text)]


def extract_funnel_signals(html: str, url: str = "") -> dict[str, Any]:
    """Deterministically extract verifiable B2B funnel signals from raw HTML."""
    title_match = _TITLE_RE.search(html)
    meta_match = _META_DESC_RE.search(html)

    cta_links: list[str] = []
    seen_ctas: set[str] = set()
    for href, label in _CTA_LINK_RE.findall(html):
        clean_label = re.sub(r"\s+", " ", label).strip()
        if not clean_label:
            continue
        if _CTA_KEYWORD_RE.search(clean_label) or _CTA_KEYWORD_RE.search(href):
            entry = f"{clean_label} -> {href.strip()}"
            if entry not in seen_ctas:
                seen_ctas.add(entry)
                cta_links.append(entry)
        if len(cta_links) >= 8:
            break

    return {
        "url": url or None,
        "page_title": (
            re.sub(r"\s+", " ", title_match.group(1)).strip()[:140]
            if title_match
            else None
        ),
        "meta_description": (
            re.sub(r"\s+", " ", meta_match.group(1)).strip()[:220]
            if meta_match
            else None
        ),
        "has_form": bool(_FORM_RE.search(html)),
        "has_pricing_link": bool(_PRICING_RE.search(html)),
        "booking_tools": _detect(html, _BOOKING_PATTERNS),
        "chat_widgets": _detect(html, _CHAT_PATTERNS),
        "analytics_pixels": _detect(html, _PIXEL_PATTERNS),
        "cta_links": cta_links,
    }


def fetch_and_audit(url: str, timeout: int = 12) -> dict[str, Any]:
    """Fetch a validated public URL and return structured verified funnel evidence."""
    if not is_safe_public_url(url):
        return {
            "url": url,
            "site_fetched": False,
            "fetch_error": "blocked_or_invalid_url",
        }

    req = urllib.request.Request(
        url,
        headers={"User-Agent": "n8n-gtm-signal-engine/1.0 (+funnel-auditor)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            final_url = resp.geturl()
            if not is_safe_public_url(final_url):
                return {
                    "url": final_url,
                    "site_fetched": False,
                    "fetch_error": "redirected_to_blocked_url",
                }
            raw_bytes = resp.read(2_000_000)
            html = raw_bytes.decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        return {
            "url": url,
            "site_fetched": False,
            "fetch_error": str(exc),
        }

    signals = extract_funnel_signals(html, url=final_url)
    return {
        "site_fetched": len(html) > 50,
        "fetch_error": None,
        **signals,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Extract verified B2B funnel signals from a URL or local HTML file."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--url", help="Public http(s) URL to fetch and audit.")
    group.add_argument("--html-file", help="Path to a local HTML file for offline auditing.")
    parser.add_argument("--timeout", type=int, default=12, help="HTTP timeout in seconds.")
    args = parser.parse_args(argv)

    if args.url:
        result = fetch_and_audit(args.url, timeout=args.timeout)
    else:
        html_path = Path(args.html_file)
        html = html_path.read_text(encoding="utf-8", errors="replace")
        result = {
            "site_fetched": True,
            "fetch_error": None,
            **extract_funnel_signals(html, url=str(html_path)),
        }

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
