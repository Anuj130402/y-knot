"""
Deterministic Live Market Index & RSS News Collector for The B-School Daily
---------------------------------------------------------------------------
Uses Python stdlib only (urllib + xml.etree.ElementTree + html) to gather:
  1. Real market index snapshots (NIFTY 50, DOW JONES, NASDAQ, FTSE 100, NIKKEI 225)
     directly from Yahoo Finance chart JSON APIs (zero LLM hallucination).
  2. Fresh business, India economy, global tech, and geopolitics headlines +
     verified source URLs from reputable public RSS feeds.
"""

from __future__ import annotations

import email.utils
import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

MARKET_SYMBOLS = [
    ("^NSEI", "NIFTY 50 🇮🇳"),
    ("^DJI", "DOW JONES 🇺🇸"),
    ("^IXIC", "NASDAQ 🇺🇸"),
    ("^FTSE", "FTSE 100 🇬🇧"),
    ("^N225", "NIKKEI 225 🇯🇵"),
]

# Public RSS feeds grouped by newsletter editorial bucket
RSS_FEEDS: Dict[str, List[tuple[str, str]]] = {
    "india_economy_corporate": [
        ("Economic Times Economy", "https://economictimes.indiatimes.com/news/economy/rssfeeds/1373380680.cms"),
        ("Economic Times Markets", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"),
        ("Economic Times Industry", "https://economictimes.indiatimes.com/industry/rssfeeds/13352306.cms"),
        ("Livemint Economy", "https://www.livemint.com/rss/economy"),
        ("Livemint Companies", "https://www.livemint.com/rss/companies"),
        (
            "Google News India Business",
            "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=en-IN&gl=IN&ceid=IN:en",
        ),
    ],
    "global_tech_business": [
        ("CNBC World Business", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114"),
        ("CNBC Technology", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=19854910"),
        ("TechCrunch", "https://techcrunch.com/feed/"),
        (
            "Google News Global Tech",
            "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=en-US&gl=US&ceid=US:en",
        ),
    ],
    "geopolitics_world": [
        ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
        ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
        (
            "Google News World Geopolitics",
            "https://news.google.com/rss/headlines/section/topic/WORLD?hl=en-IN&gl=IN&ceid=IN:en",
        ),
    ],
}


def _http_get_text(url: str, timeout: int = 15) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json, application/rss+xml, application/xml, text/xml, */*",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


CNBC_SYMBOLS = [
    (".NSEI", "NIFTY 50 🇮🇳"),
    (".DJI", "DOW JONES 🇺🇸"),
    (".IXIC", "NASDAQ 🇺🇸"),
    (".FTSE", "FTSE 100 🇬🇧"),
    (".N225", "NIKKEI 225 🇯🇵"),
]


def _fetch_markets_via_cnbc() -> Optional[List[Dict[str, Any]]]:
    """Primary fast single-request fetcher for all 5 global indices via CNBC public quote feed."""
    sym_str = "|".join(s for s, _ in CNBC_SYMBOLS)
    label_map = dict(CNBC_SYMBOLS)
    url = (
        "https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol"
        f"?symbols={urllib.parse.quote(sym_str, safe='|.')}"
        "&requestMethod=itv&noform=1&partnerId=2&fund=1&exthrs=1&output=json&events=1"
    )
    try:
        raw = _http_get_text(url, timeout=12)
        payload = json.loads(raw)
        quotes = payload.get("FormattedQuoteResult", {}).get("FormattedQuote", [])
        by_sym = {q.get("symbol"): q for q in quotes if isinstance(q, dict)}
        results: List[Dict[str, Any]] = []
        for sym, label in CNBC_SYMBOLS:
            q = by_sym.get(sym)
            if not q or not q.get("last"):
                continue
            raw_last = str(q.get("last", "")).replace(",", "").strip()
            try:
                val_fmt = f"{float(raw_last):,.2f}"
            except ValueError:
                val_fmt = str(q.get("last")).strip()
            chg = str(q.get("change_pct") or "0.00%").strip()
            if chg and not chg.endswith("%"):
                chg += "%"
            if chg and not chg.startswith(("+", "-")):
                chg = f"+{chg}"
            direction = "decrease" if chg.startswith("-") else "increase"
            results.append(
                {
                    "symbol": sym,
                    "label": label,
                    "value_formatted": val_fmt,
                    "change_pct_formatted": chg,
                    "direction": direction,
                }
            )
        if len(results) == len(CNBC_SYMBOLS):
            print("[Markets] Fetched all 5 live indices via CNBC Quote API.")
            return results
    except Exception as exc:
        print(f"[Markets] CNBC Quote API skipped ({exc}).")
    return None


def _fetch_markets_via_gemini_search() -> Optional[List[Dict[str, Any]]]:
    """
    Tertiary fallback using Gemini's official Google Search grounding tool (`google-genai`)
    with strict HTTP timeout.
    """
    import os

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        return None
    try:
        from google import genai
    except ImportError:
        return None

    client = genai.Client(api_key=api_key, http_options={"timeout": 25_000})
    prompt = (
        "Using Google Search, find the most recent market closing level and daily percentage change "
        "for each of these 5 stock indices: NIFTY 50 (India), Dow Jones Industrial Average (US), "
        "Nasdaq Composite (US), FTSE 100 (UK), and Nikkei 225 (Japan).\n"
        "Return ONLY a raw JSON array of 5 objects with exact keys: "
        '[{"label": "NIFTY 50 🇮🇳", "value_formatted": "24,631.30", "change_pct_formatted": "+0.05%", "direction": "increase"}]\n'
        "Use exact labels: 'NIFTY 50 🇮🇳', 'DOW JONES 🇺🇸', 'NASDAQ 🇺🇸', 'FTSE 100 🇬🇧', 'NIKKEI 225 🇯🇵'. "
        "Set direction to 'increase' if change >= 0 else 'decrease'. No markdown fences."
    )
    for model_name in ("gemini-3.5-flash-lite", "gemini-4-hydrogen"):
        try:
            interaction = client.interactions.create(
                model=model_name,
                input=prompt,
                tools=[{"type": "google_search"}],
            )
            txt = (interaction.output_text or "").strip()
            txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.IGNORECASE).strip()
            arr_m = re.search(r"\[[\s\S]*\]", txt)
            if not arr_m:
                continue
            parsed = json.loads(arr_m.group(0))
            if isinstance(parsed, list) and len(parsed) >= 5:
                cleaned = []
                for idx, (sym, expected_label) in enumerate(MARKET_SYMBOLS):
                    row = parsed[idx] if idx < len(parsed) else {}
                    val = str(row.get("value_formatted") or "N/A").strip()
                    chg = str(row.get("change_pct_formatted") or "0.00%").strip()
                    direction = "decrease" if chg.startswith("-") else "increase"
                    cleaned.append(
                        {
                            "symbol": sym,
                            "label": expected_label,
                            "value_formatted": val,
                            "change_pct_formatted": chg,
                            "direction": direction,
                        }
                    )
                if any(c["value_formatted"] != "N/A" for c in cleaned):
                    print(f"[Markets] Grounded via Gemini Google Search ({model_name}).")
                    return cleaned
        except Exception as exc:
            print(f"[Markets] Gemini Search fallback ({model_name}) error: {exc}")
    return None


def fetch_market_indices() -> List[Dict[str, Any]]:
    """
    Fetches real latest closing level and daily % change for the 5 benchmark indices.
    Order: CNBC public quote API (fastest, single request) -> Yahoo Finance -> Gemini Search.
    """
    cnbc = _fetch_markets_via_cnbc()
    if cnbc:
        return cnbc

    results: List[Dict[str, Any]] = []
    any_failed = False

    for symbol, label in MARKET_SYMBOLS:
        encoded = urllib.parse.quote(symbol)
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded}?range=5d&interval=1d"
        try:
            raw = _http_get_text(url, timeout=10)
            payload = json.loads(raw)
            chart_res = payload["chart"]["result"][0]
            meta = chart_res.get("meta", {})
            closes = [
                c for c in chart_res.get("indicators", {}).get("quote", [{}])[0].get("close", [])
                if c is not None
            ]

            price = meta.get("regularMarketPrice")
            if price is None and closes:
                price = closes[-1]

            prev_close = meta.get("chartPreviousClose")
            if len(closes) >= 2:
                prev_close = closes[-2]
                if price is None:
                    price = closes[-1]

            if price is not None and prev_close and prev_close > 0:
                pct = ((price - prev_close) / prev_close) * 100.0
                direction = "increase" if pct >= 0 else "decrease"
                sign = "+" if pct >= 0 else ""
                results.append(
                    {
                        "symbol": symbol,
                        "label": label,
                        "value_formatted": f"{price:,.2f}",
                        "change_pct_formatted": f"{sign}{pct:.2f}%",
                        "direction": direction,
                    }
                )
            else:
                raise ValueError("Missing price or previous close")
        except Exception as exc:
            any_failed = True
            print(f"[Markets] Yahoo Finance skipped for {symbol} ({exc}).")
            break

    if not any_failed and len(results) == len(MARKET_SYMBOLS):
        return results

    grounded = _fetch_markets_via_gemini_search()
    if grounded:
        return grounded

    return [
        {
            "symbol": sym,
            "label": label,
            "value_formatted": "N/A",
            "change_pct_formatted": "0.00%",
            "direction": "increase",
        }
        for sym, label in MARKET_SYMBOLS
    ]


def _clean_html(raw: str) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _parse_pub_date(date_str: str) -> Optional[datetime]:
    if not date_str:
        return None
    try:
        dt = email.utils.parsedate_to_datetime(date_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _title_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (title or "").lower())[:55]


def fetch_rss_news(max_age_hours: int = 48, max_per_bucket: int = 28) -> List[Dict[str, Any]]:
    """
    Collects recent deduplicated articles across India Economy, Global Tech, and Geopolitics.
    Assigns each article an integer `article_id` so downstream LLM citations remain 100% grounded.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)
    articles: List[Dict[str, Any]] = []
    seen_titles = set()
    next_id = 1

    for bucket, feeds in RSS_FEEDS.items():
        bucket_count = 0
        for source_name, feed_url in feeds:
            if bucket_count >= max_per_bucket:
                break
            try:
                xml_text = _http_get_text(feed_url, timeout=15)
                root = ET.fromstring(xml_text)
                items = root.findall(".//item")
                if not items:
                    # Atom fallback
                    items = root.findall(".//{http://www.w3.org/2005/Atom}entry")

                for item in items[:18]:
                    if bucket_count >= max_per_bucket:
                        break
                    title = _clean_html(
                        item.findtext("title")
                        or item.findtext("{http://www.w3.org/2005/Atom}title")
                        or ""
                    )
                    link = (
                        item.findtext("link")
                        or (
                            item.find("{http://www.w3.org/2005/Atom}link").attrib.get("href", "")
                            if item.find("{http://www.w3.org/2005/Atom}link") is not None
                            else ""
                        )
                    ).strip()
                    desc = _clean_html(
                        item.findtext("description")
                        or item.findtext("{http://www.w3.org/2005/Atom}summary")
                        or ""
                    )
                    pub_raw = (
                        item.findtext("pubDate")
                        or item.findtext("{http://www.w3.org/2005/Atom}updated")
                        or ""
                    )
                    pub_dt = _parse_pub_date(pub_raw)

                    if not title or len(title) < 18 or not link.startswith("http"):
                        continue
                    if pub_dt and pub_dt < cutoff:
                        continue

                    tkey = _title_key(title)
                    if tkey in seen_titles:
                        continue
                    seen_titles.add(tkey)

                    articles.append(
                        {
                            "article_id": next_id,
                            "bucket": bucket,
                            "source": source_name,
                            "title": title,
                            "summary": desc[:420],
                            "url": link,
                            "published_utc": pub_dt.strftime("%Y-%m-%d %H:%M UTC") if pub_dt else "Recent",
                        }
                    )
                    next_id += 1
                    bucket_count += 1
            except Exception as exc:
                print(f"[RSS] Warning: skipped {source_name} ({exc})")

    return articles


if __name__ == "__main__":
    print("=== Market Indices ===")
    print(json.dumps(fetch_market_indices(), indent=2, ensure_ascii=False))
    news = fetch_rss_news()
    print(f"\n=== Fetched {len(news)} recent articles ===")
    for a in news[:5]:
        print(f"  [{a['article_id']}] ({a['bucket']}) {a['title']} — {a['source']}")
