#!/usr/bin/env python3
"""
Y-Knot "The B-School Daily" — Automated Daily AI Newsletter Agent
=================================================================

End-to-end daily orchestrator:
  1. Fetches real closing prices for NIFTY 50, DOW, NASDAQ, FTSE 100, NIKKEI 225.
  2. Collects fresh business, India economy, global tech, and geopolitics RSS news.
  3. Runs the 3-node LangGraph Editorial Agent (`gemini-4-hydrogen` + failover).
  4. Renders BOTH:
       - Inline email-safe HTML newsletter (shown directly in Gmail/Outlook)
       - Printable PDF attachment (`The_BSchool_Daily_YYYY-MM-DD.pdf`) matching `mm.html`
     (NEVER touches `mm.html` on your website!)
  5. Delivers via Gmail SMTP:
       - `--mode preview` (DEFAULT): Sends ONLY to PREVIEW_EMAIL / SENDER_EMAIL
       - `--mode live`: Sends to every subscriber in `yknot-website` Firestore (`subscribers`)
       - `--dry-run`: Generates HTML + PDF locally without sending any email

Environment Variables:
  GEMINI_API_KEY               Required (Gemini Developer API key)
  SENDER_EMAIL                 Gmail sender address (e.g. yknot2212@gmail.com)
  SENDER_APP_PASSWORD          16-char Google App Password (required unless --dry-run)
  PREVIEW_EMAIL                Recipient for preview mode (defaults to SENDER_EMAIL)
  NEWSLETTER_MODE              'preview' (default) or 'live'
  FIREBASE_SERVICE_ACCOUNT_JSON  Raw JSON string of Firebase service account (GitHub Actions)
  FIREBASE_SERVICE_ACCOUNT_KEY   Path to local serviceAccountKey.json (used in live mode)
"""

from __future__ import annotations

import argparse
import json
import os
import smtplib
import sys
import time
from datetime import datetime, timedelta, timezone
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Dict, List, Optional

from data_collector import fetch_market_indices, fetch_rss_news
from editorial_agent import generate_daily_newsletter_payload
from renderer import html_to_pdf, render_email_html, render_print_html


def get_ist_now() -> datetime:
    return datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)


def fetch_firestore_subscribers() -> List[Dict[str, str]]:
    """Loads subscribers from `yknot-website` Firestore `subscribers` collection."""
    import firebase_admin
    from firebase_admin import credentials, firestore

    raw_json = os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON", "").strip()
    key_path = os.environ.get("FIREBASE_SERVICE_ACCOUNT_KEY", "").strip()

    if raw_json:
        cred = credentials.Certificate(json.loads(raw_json))
    elif key_path and os.path.exists(key_path):
        cred = credentials.Certificate(key_path)
    else:
        raise RuntimeError(
            "Live mode requires FIREBASE_SERVICE_ACCOUNT_JSON or FIREBASE_SERVICE_ACCOUNT_KEY."
        )

    if not firebase_admin._apps:
        firebase_admin.initialize_app(cred)

    db = firestore.client()
    subscribers: List[Dict[str, str]] = []
    seen_emails = set()
    for doc in db.collection("subscribers").stream():
        d = doc.to_dict() or {}
        em = (d.get("email") or doc.id or "").strip().lower()
        if em and "@" in em and em not in seen_emails:
            seen_emails.add(em)
            subscribers.append({"name": (d.get("name") or "there").strip(), "email": em})
    return subscribers


def send_newsletter_emails(
    payload: Dict,
    pdf_path: Optional[Path],
    recipients: List[Dict[str, str]],
    mode: str,
    date_tag: str,
) -> None:
    sender_email = os.environ.get("SENDER_EMAIL", "yknot2212@gmail.com").strip()
    sender_password = os.environ.get("SENDER_APP_PASSWORD", "").strip()
    if not sender_password:
        raise RuntimeError("Missing SENDER_APP_PASSWORD environment variable.")

    prefix = "[PREVIEW] " if mode == "preview" else ""
    subject = f"{prefix}The B-School Daily | {payload['edition_date']}"

    pdf_bytes = pdf_path.read_bytes() if (pdf_path and pdf_path.exists()) else None
    pdf_filename = f"The_BSchool_Daily_{date_tag}.pdf"

    sent, failed = 0, 0
    with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as server:
        server.starttls()
        server.login(sender_email, sender_password)

        for rec in recipients:
            to_email = rec["email"]
            to_name = rec.get("name") or "there"
            try:
                msg = MIMEMultipart("mixed")
                msg["From"] = f"Y-Knot | The B-School Daily <{sender_email}>"
                msg["To"] = to_email
                msg["Subject"] = subject

                # Multipart/alternative for plain-text + rich inline HTML
                alt = MIMEMultipart("alternative")
                plain_fallback = (
                    f"Hi {to_name},\n\n"
                    f"The B-School Daily ({payload['edition_date']}) is ready.\n"
                    f"Lead Story: {payload['lead_story']['subtitle']}\n"
                    f"The Data Point: {payload['data_point']['hero_number']} — {payload['data_point']['context']}\n\n"
                    "Open this email in HTML view or check the attached PDF for the full edition.\n\n"
                    "Best,\nThe Y-Knot Team"
                )
                email_html = render_email_html(payload, recipient_name=to_name)
                alt.attach(MIMEText(plain_fallback, "plain", "utf-8"))
                alt.attach(MIMEText(email_html, "html", "utf-8"))
                msg.attach(alt)

                # Attach printable PDF matching `mm.html`
                if pdf_bytes:
                    part = MIMEApplication(pdf_bytes, _subtype="pdf")
                    part.add_header("Content-Disposition", "attachment", filename=pdf_filename)
                    msg.attach(part)

                server.send_message(msg)
                sent += 1
                print(f"  [Mail] Sent to {to_email}")
                if len(recipients) > 1:
                    time.sleep(0.4)
            except Exception as exc:
                failed += 1
                print(f"  [Mail] FAILED for {to_email}: {exc}")

    print(f"[Mail] Delivery finished ({mode} mode): {sent} sent, {failed} failed.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Y-Knot's automated daily AI newsletter agent.")
    parser.add_argument(
        "--mode",
        choices=["preview", "live"],
        default=os.environ.get("NEWSLETTER_MODE", "preview").strip().lower(),
        help="'preview' sends only to PREVIEW_EMAIL; 'live' sends to all Firestore subscribers.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate HTML + PDF + JSON locally without sending any emails.",
    )
    parser.add_argument(
        "--hours",
        type=int,
        default=48,
        help="Lookback window in hours for RSS news feeds (default: 48).",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=str(Path(__file__).resolve().parent / "output"),
        help="Directory to write generated edition HTML, PDF, and JSON.",
    )
    args = parser.parse_args()

    ist_now = get_ist_now()
    date_tag = ist_now.strftime("%Y-%m-%d")
    edition_date_display = ist_now.strftime("%A, %B %d, %Y")

    out_dir = Path(args.output_dir) / date_tag
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"=== Y-Knot B-School Daily AI Agent ({edition_date_display}) ===")
    print("[1/4] Fetching live market indices & recent RSS news...")
    market_indices = fetch_market_indices()
    raw_articles = fetch_rss_news(max_age_hours=args.hours)
    print(f"      -> {len(market_indices)} market tiles, {len(raw_articles)} verified news articles.")
    if len(raw_articles) < 10:
        print("ERROR: Too few RSS articles fetched; aborting edition generation.", file=sys.stderr)
        sys.exit(1)

    print("[2/4] Running LangGraph Editorial Agent (Curate -> Write -> Ground URLs)...")
    payload = generate_daily_newsletter_payload(
        market_indices=market_indices,
        raw_articles=raw_articles,
        edition_date=edition_date_display,
    )
    print(f"      -> Lead Story: {payload['lead_story']['subtitle']}")
    print(f"      -> Model Used: {payload.get('model_used')}")

    print("[3/4] Rendering HTML (Email + Print) and generating PDF attachment...")
    json_path = out_dir / f"edition_{date_tag}.json"
    print_html_path = out_dir / f"The_BSchool_Daily_{date_tag}.html"
    email_html_path = out_dir / f"email_body_{date_tag}.html"
    pdf_path = out_dir / f"The_BSchool_Daily_{date_tag}.pdf"

    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print_html_path.write_text(render_print_html(payload), encoding="utf-8")
    email_html_path.write_text(render_email_html(payload, recipient_name="Preview Reader"), encoding="utf-8")

    pdf_ok = html_to_pdf(str(print_html_path), str(pdf_path))
    print(f"      -> Print HTML: {print_html_path}")
    print(f"      -> Email HTML: {email_html_path}")
    print(f"      -> PDF Ready:  {pdf_path if pdf_ok else 'SKIPPED (no headless Chrome found)'}")

    if args.dry_run:
        print("[4/4] Dry-run complete (no emails sent). Inspect the HTML/PDF above!")
        return

    print(f"[4/4] Delivering newsletter in '{args.mode.upper()}' mode (Inline HTML + PDF)...")
    if args.mode == "preview":
        preview_email = (
            os.environ.get("PREVIEW_EMAIL")
            or os.environ.get("SENDER_EMAIL")
            or "yknot2212@gmail.com"
        ).strip()
        recipients = [{"name": "Anuj (Preview)", "email": preview_email}]
    else:
        recipients = fetch_firestore_subscribers()
        print(f"      -> Loaded {len(recipients)} subscribers from Firestore.")

    if not recipients:
        print("No recipients found; exiting.")
        return

    send_newsletter_emails(
        payload=payload,
        pdf_path=pdf_path if pdf_ok else None,
        recipients=recipients,
        mode=args.mode,
        date_tag=date_tag,
    )


if __name__ == "__main__":
    main()
