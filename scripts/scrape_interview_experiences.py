#!/usr/bin/env python3
"""
Y-Knot MBA Interview Experience Scraper, PII Redactor & JSON Compiler
=====================================================================

Gathers recent B-School GDPI / Personal Interview experiences from:
  1. Reddit communities (r/CATpreparation, r/MBAIndia, r/Indian_Academia) via
     Reddit's public JSON search endpoints (or optional Reddit OAuth env vars).
  2. Optional public web/forum URLs (--urls-file) such as Pagalguy / Medium blogs.
  3. Optional raw text dumps (--raw-file, posts separated by '---') for copy-pasted
     Quora / Telegram / Google Form submissions (since Quora blocks unauthenticated
     bots behind login/anti-bot gates).

Then runs a two-stage redaction & structuring pipeline:
  - Stage 1 (Regex PII Scrubber): Removes emails, phone numbers, social handles,
    Reddit usernames, roll numbers, and self-introduction / salutation name patterns.
  - Stage 2 (Gemini Structured Extraction via `google-genai` >= 3.8.0): Filters out
    non-transcript chatter, redacts candidate & panelist personal names (while
    preserving public figures like ministers/CEOs), canonicalizes B-school names
    (e.g. "SP Jain" -> "SPJIMR"), and outputs the exact `transcripts.json` schema.

Zero third-party HTTP/HTML dependencies required (uses Python stdlib for fetching/HTML);
only `google-genai` is needed for AI redaction & structuring:
    pip install -U google-genai

Usage examples:
    # 1. Scrape recent Reddit transcripts + redact & compile with Gemini:
    export GEMINI_API_KEY="your-api-key"
    python3 scrape_interview_experiences.py \
        --existing ../../to-upload4/transcripts.json \
        --output new_transcripts.json \
        --days 365 --limit 25

    # 2. Also ingest manually saved Quora/Telegram posts from a text file:
    python3 scrape_interview_experiences.py \
        --raw-file raw_quora_posts.txt \
        --existing ../../to-upload4/transcripts.json \
        --output new_transcripts.json

    # 3. Dry-run without Gemini API key (uses heuristic parser + regex redaction):
    python3 scrape_interview_experiences.py --no-llm --limit 10 --output preview.json
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# Configuration & Canonical B-School Mapping
# ---------------------------------------------------------------------------

DEFAULT_SUBREDDITS = ["CATpreparation", "MBAIndia", "Indian_Academia"]

DEFAULT_SEARCH_QUERIES = [
    "interview transcript",
    "PI transcript",
    "interview experience P1 P2",
    "GDPI transcript",
    "WAT PI experience",
]

SCHOOL_CANONICAL_MAP = {
    "spjimr": "SPJIMR",
    "sp jain": "SPJIMR",
    "s.p. jain": "SPJIMR",
    "s p jain": "SPJIMR",
    "iim ahmedabad": "IIM Ahmedabad",
    "iima": "IIM Ahmedabad",
    "iim-a": "IIM Ahmedabad",
    "iim bangalore": "IIM Bangalore",
    "iimb": "IIM Bangalore",
    "iim-b": "IIM Bangalore",
    "iim calcutta": "IIM Calcutta",
    "iimc": "IIM Calcutta",
    "iim-c": "IIM Calcutta",
    "iim lucknow": "IIM Lucknow",
    "iiml": "IIM Lucknow",
    "iim-l": "IIM Lucknow",
    "iim kozhikode": "IIM Kozhikode",
    "iimk": "IIM Kozhikode",
    "iim-k": "IIM Kozhikode",
    "iim indore": "IIM Indore",
    "iimi": "IIM Indore",
    "iim-i": "IIM Indore",
    "iim shillong": "IIM Shillong",
    "iims": "IIM Shillong",
    "iim mumbai": "IIM Mumbai",
    "nitie": "IIM Mumbai",
    "iim cap": "IIM CAP",
    "cap interview": "IIM CAP",
    "xlri hrm": "XLRI HRM",
    "xlri hr": "XLRI HRM",
    "xlri bm": "XLRI BM",
    "xlri": "XLRI BM",
    "mdi gurgaon": "MDI Gurgaon",
    "mdi gurugram": "MDI Gurgaon",
    "mdi": "MDI Gurgaon",
    "iift": "IIFT Delhi",
    "sibm pune": "SIBM Pune",
    "sibm": "SIBM Pune",
    "fms delhi": "FMS Delhi",
    "fms": "FMS Delhi",
    "isb": "ISB",
    "nmims": "NMIMS Mumbai",
    "jbims": "JBIMS Mumbai",
    "sjmsom": "SJMSOM IIT Bombay",
    "iit bombay": "SJMSOM IIT Bombay",
    "dms iit delhi": "DMS IIT Delhi",
    "tiss": "TISS Mumbai",
}

USER_AGENT = "Mozilla/5.0 (compatible; YKnotTranscriptCurator/1.0; +https://yknot.app)"


# ---------------------------------------------------------------------------
# Structured Output Schema for Gemini Interactions API (`google-genai`)
# ---------------------------------------------------------------------------

@dataclass
class ExtractedTranscript:
    is_interview_transcript: bool
    school: str
    profile: str
    workex: str
    verdict: str
    summary: str
    transcript: str


EXTRACTED_TRANSCRIPT_JSON_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "is_interview_transcript": {
            "type": "boolean",
            "description": (
                "True ONLY if the text contains an actual MBA/B-school interview experience "
                "with real questions asked by panelists. False if it is a general query, "
                "profile review request, meme, or coaching ad."
            ),
        },
        "school": {
            "type": "string",
            "description": (
                "Canonical B-school name, e.g. 'SPJIMR' (use 'SPJIMR' for SP Jain), "
                "'IIM Ahmedabad', 'IIM Bangalore', 'IIM Calcutta', 'IIM Lucknow', "
                "'IIM Kozhikode', 'IIM Indore', 'IIM Shillong', 'IIM Mumbai', 'IIM CAP', "
                "'XLRI BM', 'XLRI HRM', 'MDI Gurgaon', 'IIFT Delhi', 'SIBM Pune', 'FMS Delhi', 'ISB'."
            ),
        },
        "profile": {
            "type": "string",
            "description": (
                "Candidate academic/exam profile (e.g. '9/9/8; CAT: 99.4%ile; GEM'). "
                "Use 'Not Specified' if not mentioned. Never output 'nan'."
            ),
        },
        "workex": {
            "type": "string",
            "description": (
                "Candidate work experience summary (e.g. 'Fresher' or '18 Months (Analytics Consulting)'). "
                "Use 'Not Specified' if not mentioned."
            ),
        },
        "verdict": {
            "type": "string",
            "enum": ["Converted", "Waitlisted", "Rejected", "Not Mentioned"],
            "description": "Admission outcome if stated, otherwise 'Not Mentioned'.",
        },
        "summary": {
            "type": "string",
            "description": (
                "Concise 140-180 character preview of the rounds/topics covered "
                "(e.g. 'WAT Topic: ... Panel: 2 Males. Questions on DCF valuation, semiconductor policy, and hobbies.')."
            ),
        },
        "transcript": {
            "type": "string",
            "description": (
                "Cleanly formatted, PII-redacted interview transcript using speaker labels like "
                "'WAT Topic:', 'GD Topic:', 'Extempore:', 'P1:', 'P2:', 'Candidate:'. "
                "CRITICAL: Redact ALL personal names of the candidate, fellow interviewees, and "
                "panelists/professors (replace with '[Candidate]' or '[Panelist]'), as well as "
                "emails, phone numbers, roll numbers, and usernames. Keep names of public figures "
                "(politicians, authors, athletes, CEOs) intact when part of GK/interview questions."
            ),
        },
    },
    "required": [
        "is_interview_transcript",
        "school",
        "profile",
        "workex",
        "verdict",
        "summary",
        "transcript",
    ],
}


# ---------------------------------------------------------------------------
# Lightweight HTML-to-Text Parser (Stdlib, No External Dependency Needed)
# ---------------------------------------------------------------------------

class _VisibleTextExtractor(HTMLParser):
    SKIP_TAGS = {"script", "style", "nav", "footer", "header", "noscript", "svg"}

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._in_title = False
        self.title_parts: List[str] = []
        self.text_parts: List[str] = []

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        t = tag.lower()
        if t in self.SKIP_TAGS:
            self._skip_depth += 1
        elif t == "title":
            self._in_title = True
        elif t in {"p", "br", "div", "li", "h1", "h2", "h3", "h4", "tr", "blockquote"}:
            self.text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self.SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif t == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data.strip())
        elif self._skip_depth == 0:
            stripped = data.strip()
            if stripped:
                self.text_parts.append(stripped + " ")


def html_to_title_and_text(raw_html: str) -> tuple[str, str]:
    parser = _VisibleTextExtractor()
    parser.feed(raw_html)
    title = " ".join(parser.title_parts).strip()
    body = "".join(parser.text_parts)
    body = re.sub(r"[ \t]+", " ", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    return title, body


# ---------------------------------------------------------------------------
# Stage 1: Deterministic Regex PII Redactor
# ---------------------------------------------------------------------------

def regex_redact_pii(text: str) -> str:
    """Scrub obvious PII before sending downstream or saving locally."""
    if not text:
        return ""

    cleaned = text

    # Emails
    cleaned = re.sub(
        r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
        "[REDACTED_EMAIL]",
        cleaned,
    )

    # Phone numbers (Indian +91 / 10-digit mobile & common patterns)
    cleaned = re.sub(
        r"(?:\+91[\s-]?|(?<!\d)91[\s-])?[6-9]\d{4}[\s-]?\d{5}\b",
        "[REDACTED_PHONE]",
        cleaned,
    )

    # Reddit / social handles & profile links
    cleaned = re.sub(r"(?<!\w)/?u/[A-Za-z0-9_-]+", "[REDACTED_USER]", cleaned)
    cleaned = re.sub(
        r"https?://(?:www\.)?(?:linkedin\.com/in|instagram\.com|twitter\.com|x\.com)/[^\s)]+",
        "[REDACTED_SOCIAL_URL]",
        cleaned,
    )

    # Explicit candidate name introductions & salutations
    # Stop at lowercase conjunctions ("and", "from") by requiring capitalized name tokens without IGNORECASE on names
    cleaned = re.sub(
        r"\b([Mm]y name is|[Mm]yself|[Cc]andidate [Nn]ame\s*:)\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}",
        r"\1 [Candidate]",
        cleaned,
    )
    cleaned = re.sub(
        r"\b([Hh]ello|[Hh]i|[Ww]elcome|[Gg]ood morning|[Gg]ood afternoon)\s+(Mr\.?|Ms\.?|Mrs\.?|Miss)\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?",
        r"\1 [Candidate]",
        cleaned,
    )

    # Application / CAT registration / roll numbers
    cleaned = re.sub(
        r"\b(Roll\s*No\.?|Registration\s*No\.?|App(?:lication)?\s*ID)\s*[:#-]?\s*[A-Za-z0-9-]{5,}\b",
        r"\1: [REDACTED_ID]",
        cleaned,
        flags=re.IGNORECASE,
    )

    return cleaned


def canonicalize_school_name(raw_text: str) -> str:
    low = (raw_text or "").lower().strip()
    for key in sorted(SCHOOL_CANONICAL_MAP.keys(), key=len, reverse=True):
        if re.search(rf"\b{re.escape(key)}\b", low):
            return SCHOOL_CANONICAL_MAP[key]
    return raw_text.strip() or "Unknown B-School"


# ---------------------------------------------------------------------------
# Data Sources: Reddit, Public URLs, and Local Raw Posts
# ---------------------------------------------------------------------------

def http_get_json(url: str, headers: Dict[str, str], timeout: int = 20) -> tuple[int, Any]:
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = resp.getcode()
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
            return status, payload
    except urllib.error.HTTPError as err:
        return err.code, None


def get_reddit_headers() -> Dict[str, str]:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    client_id = os.environ.get("REDDIT_CLIENT_ID")
    client_secret = os.environ.get("REDDIT_CLIENT_SECRET")
    if client_id and client_secret:
        try:
            basic = base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode("ascii")
            data = urllib.parse.urlencode({"grant_type": "client_credentials"}).encode("utf-8")
            req = urllib.request.Request(
                "https://www.reddit.com/api/v1/access_token",
                data=data,
                headers={
                    "User-Agent": USER_AGENT,
                    "Authorization": f"Basic {basic}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                token = json.loads(resp.read().decode("utf-8")).get("access_token")
                if token:
                    headers["Authorization"] = f"bearer {token}"
                    print("[Reddit] Authenticated via official Reddit OAuth.")
        except Exception as exc:
            print(f"[Reddit] OAuth failed ({exc}); falling back to public JSON feed.")
    return headers


def looks_like_transcript(title: str, body: str) -> bool:
    combined = f"{title}\n{body}".lower()
    if len(body.strip()) < 350:
        return False
    interview_signals = [
        "transcript", "p1:", "p2:", "m1:", "m2:", "f1:", "q1:", "panel",
        "extempore", "wat topic", "gd topic", "interviewer", "tell me about yourself",
        "tmay", "why mba",
    ]
    return sum(1 for sig in interview_signals if sig in combined) >= 2


def fetch_reddit_candidates(
    subreddits: List[str],
    queries: List[str],
    days: int = 365,
    max_candidates: int = 30,
) -> List[Dict[str, Any]]:
    headers = get_reddit_headers()
    use_oauth = "Authorization" in headers
    base_host = "https://oauth.reddit.com" if use_oauth else "https://www.reddit.com"

    cutoff_ts = (datetime.now(timezone.utc) - timedelta(days=days)).timestamp()
    seen_post_ids = set()
    candidates: List[Dict[str, Any]] = []
    time_filter = "month" if days <= 31 else ("year" if days <= 366 else "all")

    for sub in subreddits:
        for query in queries:
            if len(candidates) >= max_candidates:
                return candidates

            params = urllib.parse.urlencode(
                {
                    "q": query,
                    "restrict_sr": "on",
                    "sort": "new",
                    "t": time_filter,
                    "limit": 50,
                }
            )
            url = f"{base_host}/r/{sub}/search.json?{params}"
            try:
                status, data = http_get_json(url, headers=headers)
                if status == 429:
                    print("[Reddit] Rate limited (429). Sleeping 10s...")
                    time.sleep(10)
                    continue
                if status != 200 or not data:
                    print(f"[Reddit] Skipping r/{sub} ('{query}'): HTTP {status}")
                    continue

                children = data.get("data", {}).get("children", [])
                for child in children:
                    post = child.get("data", {})
                    post_id = post.get("id")
                    if not post_id or post_id in seen_post_ids:
                        continue
                    seen_post_ids.add(post_id)

                    created_utc = post.get("created_utc", 0)
                    if created_utc and created_utc < cutoff_ts:
                        continue

                    title = post.get("title", "")
                    selftext = post.get("selftext", "")
                    if not looks_like_transcript(title, selftext):
                        continue

                    posted_date = datetime.fromtimestamp(created_utc, tz=timezone.utc).strftime("%Y-%m-%d")
                    candidates.append(
                        {
                            "source": f"reddit:r/{sub}",
                            "url": f"https://www.reddit.com{post.get('permalink', '')}",
                            "posted_date": posted_date,
                            "title": title,
                            "raw_text": f"Title: {title}\nDate: {posted_date}\n\n{selftext}",
                        }
                    )
                    if len(candidates) >= max_candidates:
                        return candidates

                time.sleep(2.0)
            except Exception as exc:
                print(f"[Reddit] Error querying r/{sub} for '{query}': {exc}")

    return candidates


def fetch_public_urls(urls_file: str) -> List[Dict[str, Any]]:
    """
    Fetches publicly accessible forum/blog URLs from a text file (one URL per line).
    Sites gated behind login walls or anti-bot challenges (like Quora) are never
    bypassed; copy/paste those posts into --raw-file instead.
    """
    results: List[Dict[str, Any]] = []
    if not os.path.exists(urls_file):
        print(f"[URLs] File not found: {urls_file}")
        return results

    with open(urls_file, "r", encoding="utf-8") as f:
        urls = [line.strip() for line in f if line.strip() and not line.startswith("#")]

    for url in urls:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw_html = resp.read().decode("utf-8", errors="replace")
            title, text = html_to_title_and_text(raw_html)
            if len(text) < 300:
                print(f"[URLs] Skipping {url} (too little readable text; likely login-gated).")
                continue
            results.append(
                {
                    "source": "web_url",
                    "url": url,
                    "posted_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                    "title": title or url,
                    "raw_text": f"Title: {title or url}\n\n{text[:12000]}",
                }
            )
            time.sleep(1.5)
        except urllib.error.HTTPError as err:
            print(
                f"[URLs] Skipping {url} (HTTP {err.code} - gated/protected; "
                "copy text into --raw-file instead)."
            )
        except Exception as exc:
            print(f"[URLs] Failed to fetch {url}: {exc}")

    return results


def load_raw_posts_file(raw_file: str) -> List[Dict[str, Any]]:
    """Loads manually pasted posts (e.g. from Quora / Telegram) separated by '---'."""
    if not os.path.exists(raw_file):
        print(f"[RawFile] File not found: {raw_file}")
        return []

    with open(raw_file, "r", encoding="utf-8") as f:
        content = f.read()

    chunks = [c.strip() for c in re.split(r"\n-{3,}\n", content) if len(c.strip()) >= 150]
    items = []
    for idx, chunk in enumerate(chunks, start=1):
        first_line = chunk.splitlines()[0][:100]
        items.append(
            {
                "source": f"raw_file:{os.path.basename(raw_file)}#{idx}",
                "url": "",
                "posted_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                "title": first_line,
                "raw_text": chunk,
            }
        )
    return items


# ---------------------------------------------------------------------------
# Stage 2: Gemini Structured Redaction & Schema Extraction (`google-genai`)
# ---------------------------------------------------------------------------

def extract_with_gemini(client: Any, scrubbed_text: str, model_name: str) -> Optional[ExtractedTranscript]:
    """Uses Gemini Interactions API structured output to redact names & structure JSON."""
    prompt = f"""You are curating recent Indian MBA / B-School GDPI interview experiences for the Y-Knot Interview Vault.

Analyze the following raw post (which has already undergone basic regex scrubbing):
1. Determine if it is a genuine B-school interview experience/transcript containing real interview questions.
2. Canonicalize the B-school name (e.g., always map 'SP Jain' / 'S.P. Jain' -> 'SPJIMR', 'IIMA' -> 'IIM Ahmedabad', 'XLRI Jamshedpur HR' -> 'XLRI HRM', etc.).
3. REDACT ALL PERSONAL NAMES & PII:
   - Replace any candidate's real name, panelist/professor's real name, or fellow student's name with '[Candidate]' or '[Panelist]'.
   - Remove any college roll numbers, exact home addresses, or social usernames.
   - DO NOT redact public figures (e.g., politicians, RBI governors, CEOs, athletes, authors) mentioned in GK or opinion questions.
4. Format `transcript` cleanly with line breaks between turns (`WAT Topic:`, `GD Topic:`, `Extempore:`, `P1:`, `P2:`, `Candidate:`).

RAW POST:
\"\"\"
{scrubbed_text[:14000]}
\"\"\"
"""
    interaction = client.interactions.create(
        model=model_name,
        input=prompt,
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": EXTRACTED_TRANSCRIPT_JSON_SCHEMA,
        },
    )
    parsed = json.loads(interaction.output_text)
    return ExtractedTranscript(
        is_interview_transcript=bool(parsed.get("is_interview_transcript", False)),
        school=str(parsed.get("school", "Unknown B-School")),
        profile=str(parsed.get("profile", "Not Specified")),
        workex=str(parsed.get("workex", "Not Specified")),
        verdict=str(parsed.get("verdict", "Not Mentioned")),
        summary=str(parsed.get("summary", "")),
        transcript=str(parsed.get("transcript", "")),
    )


def heuristic_extract(item: Dict[str, Any], scrubbed_text: str) -> ExtractedTranscript:
    """Offline fallback (--no-llm) using regex heuristics."""
    school = canonicalize_school_name(f"{item.get('title', '')} {scrubbed_text[:400]}")

    profile_match = re.search(
        r"(?:profile|acads|academics|cat|xat|snap)\s*[:\-]\s*([^\n]{5,120})",
        scrubbed_text,
        flags=re.IGNORECASE,
    )
    workex_match = re.search(
        r"(?:work\s*ex(?:perience)?)\s*[:\-]\s*([^\n]{3,100})",
        scrubbed_text,
        flags=re.IGNORECASE,
    )

    low = scrubbed_text.lower()
    if "converted" in low or "verdict: convert" in low:
        verdict = "Converted"
    elif "waitlist" in low:
        verdict = "Waitlisted"
    elif "rejected" in low:
        verdict = "Rejected"
    else:
        verdict = "Not Mentioned"

    body_lines = [ln.strip() for ln in scrubbed_text.splitlines() if ln.strip()]
    clean_body = "\n\n".join(body_lines)
    summary = re.sub(r"\s+", " ", clean_body)[:165] + "..."

    return ExtractedTranscript(
        is_interview_transcript=True,
        school=school,
        profile=profile_match.group(1).strip() if profile_match else "Not Specified",
        workex=workex_match.group(1).strip() if workex_match else ("Fresher" if "fresher" in low else "Not Specified"),
        verdict=verdict,
        summary=summary,
        transcript=clean_body,
    )


# ---------------------------------------------------------------------------
# Deduplication & Compilation into `transcripts.json` Format
# ---------------------------------------------------------------------------

def fingerprint(text: str) -> str:
    norm = re.sub(r"\W+", "", (text or "").lower())[:600]
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scrape, redact, and compile recent MBA interview experiences for Y-Knot."
    )
    parser.add_argument(
        "--subreddits",
        nargs="+",
        default=DEFAULT_SUBREDDITS,
        help="Subreddits to search (default: CATpreparation MBAIndia Indian_Academia)",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=365,
        help="Only include Reddit posts from the last N days (default: 365)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=20,
        help="Maximum candidate posts to process (default: 20)",
    )
    parser.add_argument(
        "--urls-file",
        type=str,
        default="",
        help="Optional path to a .txt file of public web/forum URLs (one per line)",
    )
    parser.add_argument(
        "--raw-file",
        type=str,
        default="",
        help="Optional path to a .txt file of manually pasted Quora/Telegram posts separated by '---'",
    )
    parser.add_argument(
        "--skip-reddit",
        action="store_true",
        help="Skip Reddit scraping (useful when only processing --raw-file or --urls-file)",
    )
    parser.add_argument(
        "--existing",
        type=str,
        default="",
        help="Path to existing transcripts.json to continue IDs and deduplicate",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="new_transcripts_compiled.json",
        help="Output JSON file ready for Y-Knot website upload",
    )
    parser.add_argument(
        "--merge-into-existing",
        action="store_true",
        help="Also write the combined (existing + new) array to --output",
    )
    parser.add_argument(
        "--model",
        type=str,
        default="gemini-4-hydrogen",
        help="Gemini model for PII redaction & structuring (default: gemini-4-hydrogen)",
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Run offline using only regex PII scrubbing and heuristic extraction",
    )
    args = parser.parse_args()

    existing_items: List[Dict[str, Any]] = []
    seen_hashes = set()
    next_id = 1

    if args.existing and os.path.exists(args.existing):
        with open(args.existing, "r", encoding="utf-8") as f:
            existing_items = json.load(f)
        for item in existing_items:
            seen_hashes.add(fingerprint(item.get("transcript", "")))
            if isinstance(item.get("id"), int):
                next_id = max(next_id, item["id"] + 1)
        print(f"[Init] Loaded {len(existing_items)} existing transcripts (next ID: {next_id}).")

    gemini_client = None
    if not args.no_llm:
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            print(
                "ERROR: GEMINI_API_KEY environment variable is not set.\n"
                "Export GEMINI_API_KEY='...' for high-accuracy AI redaction & structuring, "
                "or pass --no-llm to test with regex-only mode.",
                file=sys.stderr,
            )
            sys.exit(1)
        try:
            from google import genai
            gemini_client = genai.Client(api_key=api_key)
        except ImportError:
            print(
                "ERROR: `google-genai` package not installed. Run: pip install -U google-genai",
                file=sys.stderr,
            )
            sys.exit(1)

    raw_candidates: List[Dict[str, Any]] = []
    if not args.skip_reddit:
        print(f"[1/3] Searching Reddit ({', '.join(args.subreddits)}) for posts from last {args.days} days...")
        raw_candidates.extend(
            fetch_reddit_candidates(
                subreddits=args.subreddits,
                queries=DEFAULT_SEARCH_QUERIES,
                days=args.days,
                max_candidates=args.limit,
            )
        )
    if args.urls_file:
        print(f"[1/3] Fetching public URLs from {args.urls_file}...")
        raw_candidates.extend(fetch_public_urls(args.urls_file))
    if args.raw_file:
        print(f"[1/3] Loading raw pasted posts from {args.raw_file}...")
        raw_candidates.extend(load_raw_posts_file(args.raw_file))

    print(f"[2/3] Found {len(raw_candidates)} candidate posts. Running PII redaction & structuring...")

    compiled_new: List[Dict[str, Any]] = []
    staging_metadata: List[Dict[str, Any]] = []

    for idx, cand in enumerate(raw_candidates, start=1):
        scrubbed = regex_redact_pii(cand["raw_text"])
        fp = fingerprint(scrubbed)
        if fp in seen_hashes:
            print(f"  [{idx}/{len(raw_candidates)}] Skipping duplicate post: {cand['title'][:60]}")
            continue

        try:
            if gemini_client is not None:
                extracted = extract_with_gemini(gemini_client, scrubbed, args.model)
                time.sleep(0.5)
            else:
                extracted = heuristic_extract(cand, scrubbed)
        except Exception as exc:
            print(f"  [{idx}/{len(raw_candidates)}] Extraction failed ({exc}); skipping.")
            continue

        if not extracted or not extracted.is_interview_transcript:
            print(f"  [{idx}/{len(raw_candidates)}] Filtered out (not a transcript): {cand['title'][:60]}")
            continue

        final_transcript = regex_redact_pii(extracted.transcript)
        final_fp = fingerprint(final_transcript)
        if final_fp in seen_hashes:
            continue
        seen_hashes.add(fp)
        seen_hashes.add(final_fp)

        canonical_school = canonicalize_school_name(extracted.school)
        record = {
            "id": next_id,
            "school": canonical_school,
            "profile": regex_redact_pii(extracted.profile),
            "workex": regex_redact_pii(extracted.workex),
            "verdict": extracted.verdict,
            "summary": regex_redact_pii(extracted.summary),
            "transcript": final_transcript,
        }
        compiled_new.append(record)
        staging_metadata.append(
            {
                **record,
                "_source": cand["source"],
                "_source_url": cand["url"],
                "_posted_date": cand["posted_date"],
            }
        )
        print(f"  [{idx}/{len(raw_candidates)}] + Compiled #{next_id}: {canonical_school} ({extracted.verdict})")
        next_id += 1

    output_records = (existing_items + compiled_new) if args.merge_into_existing else compiled_new
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(output_records, f, indent=4, ensure_ascii=False)

    audit_path = os.path.splitext(args.output)[0] + "_with_sources.json"
    with open(audit_path, "w", encoding="utf-8") as f:
        json.dump(staging_metadata, f, indent=4, ensure_ascii=False)

    print(f"\n[3/3] Done! Compiled {len(compiled_new)} new redacted interview transcripts.")
    print(f"  -> Website-ready JSON: {args.output} ({len(output_records)} records)")
    print(f"  -> Review log (with source URLs/dates): {audit_path}")


if __name__ == "__main__":
    main()
