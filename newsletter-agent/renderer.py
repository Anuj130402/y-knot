"""
Dual Renderer for "The B-School Daily" (Y-Knot)
-----------------------------------------------
Produces BOTH:
  1. Print/PDF HTML (exact visual match to `mm.html` — Lora + Inter, Cerulean Blue `#0A3D62`
     cards, hero numbers, market tiles, numbered watch lists, and Data Point hero card)
     -> converted to crisp PDF via Headless Chrome (macOS + GitHub Actions Linux).
  2. Email-Client-Safe HTML (inline CSS + table layout so Gmail, Apple Mail, and Outlook
     display the exact same visual card design cleanly inside the email body).

NOTE: Never modifies `mm.html` on your website.
"""

from __future__ import annotations

import html
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, Optional


def _esc(text: Any) -> str:
    return html.escape(str(text or ""), quote=True)


def _highlight_metric(body: str, metric: str, inline_style: bool = False) -> str:
    safe_body = _esc(body)
    safe_metric = _esc((metric or "").strip())
    if not safe_metric or safe_metric not in safe_body:
        return safe_body
    if inline_style:
        span = (
            f'<span style="font-family:Inter,Arial,sans-serif;font-size:1.12em;'
            f'color:#0A3D62;font-weight:700;padding:1px 4px;border-radius:4px;">{safe_metric}</span>'
        )
    else:
        span = f'<span class="data-highlight">{safe_metric}</span>'
    return safe_body.replace(safe_metric, span, 1)


def _read_more_link(url: str, inline_style: bool = False) -> str:
    if not url or not url.startswith("http"):
        return ""
    safe_url = _esc(url)
    if inline_style:
        return f' <a href="{safe_url}" target="_blank" style="color:#0A3D62;font-weight:600;text-decoration:underline;">Read More</a>'
    return f' <a href="{safe_url}" target="_blank" class="read-more-link">Read More</a>'


# ---------------------------------------------------------------------------
# 1. Print/PDF HTML Renderer (Pixel-Faithful Match to `mm.html`)
# ---------------------------------------------------------------------------

def render_print_html(data: Dict[str, Any]) -> str:
    lead = data["lead_story"]
    date_str = _esc(data["edition_date"])

    imp_html = ""
    for imp in lead.get("implications", []):
        metric_cls = "implication-data1" if len(str(imp.get("metric", ""))) > 6 else "implication-data"
        imp_html += f"""
                    <li>
                        <div class="{metric_cls}">{_esc(imp.get('metric'))}</div>
                        <div><strong>{_esc(imp.get('headline'))}:</strong> {_esc(imp.get('detail'))}{_read_more_link(imp.get('url', ''))}</div>
                    </li>"""

    market_html = ""
    for m in data.get("market_indices", []):
        arrow = "📈" if m.get("direction") == "increase" else "📉"
        cls = "increase" if m.get("direction") == "increase" else "decrease"
        market_html += (
            f'<div class="market-item">'
            f'<span class="index">{_esc(m.get("label"))}</span><br>'
            f'<span class="value {cls}">{_esc(m.get("value_formatted"))}{arrow} ({_esc(m.get("change_pct_formatted"))})</span>'
            f'</div>\n                '
        )

    pulse_html = ""
    for item in data.get("market_corporate_pulse", []):
        body_hi = _highlight_metric(item.get("body", ""), item.get("highlight_metric", ""), inline_style=False)
        pulse_html += f"""
                <li><strong>{_esc(item.get('headline'))}:</strong> {body_hi}<br><small class="context-text"><strong>The Bigger Picture:</strong> {_esc(item.get('bigger_picture'))}</small>{_read_more_link(item.get('url', ''))}</li>"""

    global_html = ""
    for idx, item in enumerate(data.get("global_tech_watch", []), start=1):
        global_html += f"""
                <li><div class="list-number">{idx}</div><div><strong>{_esc(item.get('headline'))}:</strong> {_esc(item.get('summary'))}<br><small class="context-text"><strong>The Bigger Picture:</strong> {_esc(item.get('bigger_picture'))}{_read_more_link(item.get('url', ''))}</small></div></li>"""

    geo_html = ""
    for idx, item in enumerate(data.get("geopolitical_outlook", []), start=1):
        geo_html += f"""
                <li><div class="list-number">{idx}</div><div><strong>{_esc(item.get('headline'))}:</strong> {_esc(item.get('summary'))}<br><small class="context-text"><strong>The Bigger Picture:</strong> {_esc(item.get('bigger_picture'))}{_read_more_link(item.get('url', ''))}</small></div></li>"""

    dp = data["data_point"]

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=840">
    <title>The B-School Daily | {date_str}</title>
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Lora:wght@600;700&family=Inter:wght@400;500;700&display=swap');

        :root {{
            --bg-color: #F4F4F7;
            --card-color: #FFFFFF;
            --border-color: #E2E8F0;
            --text-primary: #1A202C;
            --text-secondary: #4A5568;
            --accent-primary: #0A3D62;
            --accent-secondary: #F97316;
            --color-increase: #22C55E;
            --color-decrease: #EF4444;
        }}

        @page {{
            size: A4;
            margin: 12mm;
        }}

        body {{
            background-color: var(--bg-color);
            color: var(--text-primary);
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
            margin: 0;
            padding: 20px;
            display: flex;
            justify-content: center;
            text-align: justify;
            -webkit-print-color-adjust: exact;
            print-color-adjust: exact;
        }}

        .newsletter-container {{
            width: 800px;
            max-width: 800px;
            display: grid;
            gap: 28px;
        }}

        .header {{
            text-align: center;
            padding-bottom: 16px;
            margin-bottom: 8px;
        }}

        .header h1 {{
            font-family: 'Lora', Georgia, serif;
            font-size: 4em;
            color: var(--text-primary);
            margin: 0;
            font-weight: 700;
        }}

        .header p {{
            font-size: 1.15em;
            color: var(--text-secondary);
            margin: 6px 0 0;
        }}

        .card {{
            background-color: var(--card-color);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 30px;
            box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.08);
            break-inside: avoid-page;
        }}

        .card-header {{
            border-bottom: 1px solid var(--border-color);
            padding-bottom: 12px;
            margin-bottom: 20px;
        }}

        .card-title {{
            font-family: 'Lora', Georgia, serif;
            font-size: 2.2em;
            font-weight: 700;
            color: var(--accent-primary);
            margin: 0;
        }}

        .card-subtitle {{
            font-size: 1.15em;
            color: var(--text-secondary);
            margin-top: 6px;
            margin-bottom: 0;
        }}

        .info-grid {{
            display: grid;
            grid-template-columns: 1fr 2fr;
            gap: 28px;
            align-items: center;
            margin-bottom: 22px;
        }}

        .hero-number {{
            font-family: 'Inter', sans-serif;
            font-size: 3.6em;
            font-weight: 700;
            color: var(--accent-primary);
            text-align: center;
            line-height: 1.05;
        }}

        .content-heading {{
            font-weight: 700;
            font-size: 1.12em;
            color: var(--text-primary);
            margin-bottom: 8px;
        }}

        .content-text, .context-text {{
            font-size: 0.96em;
            line-height: 1.65;
            color: var(--text-secondary);
        }}

        .context-text strong {{
            color: var(--text-primary);
            font-weight: 700;
        }}

        .read-more-link {{
            color: var(--accent-primary);
            font-weight: 600;
            text-decoration: underline;
        }}

        .implication-list {{
            list-style: none;
            padding: 0;
            margin: 0;
        }}

        .implication-list li {{
            display: flex;
            align-items: flex-start;
            gap: 16px;
            margin-bottom: 14px;
            font-size: 1.02em;
            line-height: 1.55;
            break-inside: avoid;
        }}

        .implication-data {{
            font-family: 'Inter', sans-serif;
            font-size: 2em;
            font-weight: 700;
            color: var(--accent-primary);
            line-height: 1.05;
            text-align: right;
            min-width: 135px;
        }}

        .implication-data1 {{
            font-family: 'Inter', sans-serif;
            font-size: 1.65em;
            font-weight: 700;
            color: var(--accent-primary);
            line-height: 1.05;
            text-align: right;
            min-width: 135px;
        }}

        .market-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 14px;
            margin-bottom: 22px;
        }}

        .market-item {{
            background: #F9FAFB;
            border: 1px solid var(--border-color);
            padding: 12px 14px;
            border-radius: 10px;
        }}

        .market-item .index {{ font-weight: 700; font-size: 1em; }}
        .market-item .value {{ font-size: 1.25em; font-weight: 600; font-family: 'Inter', sans-serif; }}
        .increase {{ color: var(--color-increase); }}
        .decrease {{ color: var(--color-decrease); }}

        .news-list {{
            list-style: none;
            padding: 0;
            margin: 0;
        }}

        .news-list li {{
            font-size: 1.02em;
            margin-bottom: 16px;
            line-height: 1.55;
            break-inside: avoid;
        }}

        .news-list .data-highlight {{
            font-family: 'Inter', sans-serif;
            font-size: 1.15em;
            color: var(--accent-primary);
            font-weight: 700;
            padding: 1px 4px;
            border-radius: 4px;
        }}

        .global-list {{
            list-style: none;
            padding: 0;
            margin: 0;
        }}

        .global-list li {{
            display: grid;
            grid-template-columns: 40px 1fr;
            align-items: start;
            gap: 18px;
            border-bottom: 1px solid var(--border-color);
            padding: 12px 0;
            font-size: 1em;
            line-height: 1.55;
            break-inside: avoid;
        }}
        .global-list li:last-child {{ border-bottom: none; }}

        .global-list .list-number {{
            font-family: 'Lora', Georgia, serif;
            font-size: 2.4em;
            color: var(--accent-primary);
            text-align: center;
            line-height: 1;
        }}

        .final-datapoint-card {{
            background: var(--accent-primary);
            text-align: center;
            color: #fff;
        }}

        .final-datapoint-card .card-title {{
            color: #fff;
        }}

        .final-datapoint-card .hero-number {{
            font-size: 5.5em;
            color: #fff;
            margin: 12px 0;
        }}

        .final-datapoint-card .content-text {{
            font-size: 1.2em;
            color: #E0F2FE;
            max-width: 82%;
            margin: 0 auto;
        }}

        .footer-note {{
            text-align: center;
            color: #64748B;
            font-size: 0.85em;
            padding-bottom: 10px;
        }}
    </style>
</head>
<body>
    <div class="newsletter-container">
        <div class="header">
            <h1>The B-School Daily</h1>
            <p>Your Edge in Business &amp; Beyond | {date_str}</p>
        </div>

        <!-- CARD 1: THE LEAD STORY -->
        <div class="card">
            <div class="card-header">
                <h2 class="card-title">The Lead Story</h2>
                <p class="card-subtitle">{_esc(lead.get('subtitle'))}</p>
            </div>
            <div class="info-grid">
                <div class="hero-number">{_esc(lead.get('hero_number'))}</div>
                <div>
                    <p class="content-heading">The Development (What):</p>
                    <p class="content-text">{_esc(lead.get('development_what'))}</p>
                </div>
            </div>
            <div>
                <p class="content-heading">The Business Implication (Why it Matters):</p>
                <ul class="implication-list">{imp_html}
                </ul>
            </div>
        </div>

        <!-- CARD 2: MARKET & CORPORATE PULSE -->
        <div class="card">
            <div class="card-header">
                <h2 class="card-title">Market &amp; Corporate Pulse</h2>
            </div>
            <div class="market-grid">
                {market_html}
            </div>
            <ul class="news-list">{pulse_html}
            </ul>
        </div>

        <!-- CARD 3: GLOBAL & TECH WATCH -->
        <div class="card">
            <div class="card-header">
                <h2 class="card-title">Global &amp; Tech Watch</h2>
            </div>
            <ul class="global-list">{global_html}
            </ul>
        </div>

        <!-- CARD 4: GEOPOLITICAL OUTLOOK -->
        <div class="card">
            <div class="card-header">
                <h2 class="card-title">Geopolitical Outlook</h2>
            </div>
            <ul class="global-list">{geo_html}
            </ul>
        </div>

        <!-- CARD 5: THE DATA POINT -->
        <div class="card final-datapoint-card">
            <h2 class="card-title">The Data Point</h2>
            <div class="hero-number">{_esc(dp.get('hero_number'))}</div>
            <p class="content-text">{_esc(dp.get('context'))}</p>
        </div>

        <div class="footer-note">Curated by Y-Knot AI Editorial Desk &bull; Built for MBA GDPIs</div>
    </div>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# 2. Email-Client-Safe HTML Renderer (Inline CSS + Tables for Gmail/Outlook)
# ---------------------------------------------------------------------------

def render_email_html(data: Dict[str, Any], recipient_name: str = "there") -> str:
    lead = data["lead_story"]
    date_str = _esc(data["edition_date"])
    dp = data["data_point"]

    imp_rows = ""
    for imp in lead.get("implications", []):
        imp_rows += f"""
        <tr>
            <td valign="top" width="120" style="padding:8px 14px 12px 0;font-family:Arial,sans-serif;font-size:20px;font-weight:700;color:#0A3D62;text-align:right;white-space:nowrap;">
                {_esc(imp.get('metric'))}
            </td>
            <td valign="top" style="padding:8px 0 12px 0;font-family:Arial,sans-serif;font-size:14px;line-height:1.6;color:#2D3748;">
                <strong style="color:#1A202C;">{_esc(imp.get('headline'))}:</strong> {_esc(imp.get('detail'))}{_read_more_link(imp.get('url', ''), inline_style=True)}
            </td>
        </tr>"""

    market_cells = ""
    for m in data.get("market_indices", []):
        color = "#16A34A" if m.get("direction") == "increase" else "#DC2626"
        arrow = "▲" if m.get("direction") == "increase" else "▼"
        market_cells += f"""
        <div style="display:inline-block;vertical-align:top;width:190px;margin:0 8px 10px 0;background:#F9FAFB;border:1px solid #E2E8F0;border-radius:8px;padding:10px 12px;">
            <div style="font-size:12px;font-weight:700;color:#1A202C;">{_esc(m.get('label'))}</div>
            <div style="font-size:15px;font-weight:700;color:{color};margin-top:3px;">{_esc(m.get('value_formatted'))} {arrow} ({_esc(m.get('change_pct_formatted'))})</div>
        </div>"""

    pulse_items = ""
    for item in data.get("market_corporate_pulse", []):
        body_hi = _highlight_metric(item.get("body", ""), item.get("highlight_metric", ""), inline_style=True)
        pulse_items += f"""
        <div style="margin-bottom:16px;font-size:14px;line-height:1.6;color:#2D3748;">
            <strong style="color:#1A202C;">{_esc(item.get('headline'))}:</strong> {body_hi}<br>
            <span style="font-size:13px;color:#4A5568;"><strong style="color:#1A202C;">The Bigger Picture:</strong> {_esc(item.get('bigger_picture'))}</span>{_read_more_link(item.get('url', ''), inline_style=True)}
        </div>"""

    def _numbered_rows(items):
        rows = ""
        for idx, it in enumerate(items, start=1):
            rows += f"""
            <tr>
                <td valign="top" width="38" style="padding:10px 12px 10px 0;font-family:Georgia,serif;font-size:26px;font-weight:700;color:#0A3D62;text-align:center;border-bottom:1px solid #EDF2F7;">
                    {idx}
                </td>
                <td valign="top" style="padding:10px 0;font-family:Arial,sans-serif;font-size:14px;line-height:1.6;color:#2D3748;border-bottom:1px solid #EDF2F7;">
                    <strong style="color:#1A202C;">{_esc(it.get('headline'))}:</strong> {_esc(it.get('summary'))}<br>
                    <span style="font-size:13px;color:#4A5568;"><strong style="color:#1A202C;">The Bigger Picture:</strong> {_esc(it.get('bigger_picture'))}</span>{_read_more_link(it.get('url', ''), inline_style=True)}
                </td>
            </tr>"""
        return rows

    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>The B-School Daily | {date_str}</title></head>
<body style="margin:0;padding:0;background-color:#F4F4F7;font-family:Arial,Helvetica,sans-serif;color:#1A202C;">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color:#F4F4F7;padding:20px 10px;">
<tr><td align="center">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:680px;">
        <!-- Masthead -->
        <tr><td align="center" style="padding:12px 0 24px 0;">
            <div style="font-family:Georgia,serif;font-size:38px;font-weight:700;color:#1A202C;line-height:1.15;">The B-School Daily</div>
            <div style="font-size:14px;color:#4A5568;margin-top:6px;">Your Edge in Business &amp; Beyond &bull; {date_str}</div>
            <div style="font-size:13px;color:#64748B;margin-top:8px;">Hi {_esc(recipient_name)}, your daily GDPI briefing is ready (printable PDF also attached).</div>
        </td></tr>

        <!-- CARD 1: LEAD STORY -->
        <tr><td style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:12px;padding:26px;">
            <div style="border-bottom:1px solid #E2E8F0;padding-bottom:12px;margin-bottom:18px;">
                <div style="font-family:Georgia,serif;font-size:26px;font-weight:700;color:#0A3D62;">The Lead Story</div>
                <div style="font-size:15px;color:#4A5568;margin-top:4px;">{_esc(lead.get('subtitle'))}</div>
            </div>
            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin-bottom:16px;">
                <tr>
                    <td width="160" align="center" valign="middle" style="padding-right:16px;font-size:34px;font-weight:700;color:#0A3D62;">
                        {_esc(lead.get('hero_number'))}
                    </td>
                    <td valign="top" style="font-size:14px;line-height:1.65;color:#4A5568;">
                        <strong style="color:#1A202C;display:block;margin-bottom:6px;">The Development (What):</strong>
                        {_esc(lead.get('development_what'))}
                    </td>
                </tr>
            </table>
            <div style="font-size:15px;font-weight:700;color:#1A202C;margin:10px 0 6px 0;">The Business Implication (Why it Matters):</div>
            <table role="presentation" width="100%" cellspacing="0" cellpadding="0">{imp_rows}</table>
        </td></tr>
        <tr><td height="20"></td></tr>

        <!-- CARD 2: MARKET & CORPORATE PULSE -->
        <tr><td style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:12px;padding:26px;">
            <div style="border-bottom:1px solid #E2E8F0;padding-bottom:12px;margin-bottom:18px;">
                <div style="font-family:Georgia,serif;font-size:26px;font-weight:700;color:#0A3D62;">Market &amp; Corporate Pulse</div>
            </div>
            <div style="margin-bottom:14px;">{market_cells}</div>
            {pulse_items}
        </td></tr>
        <tr><td height="20"></td></tr>

        <!-- CARD 3: GLOBAL & TECH WATCH -->
        <tr><td style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:12px;padding:26px;">
            <div style="border-bottom:1px solid #E2E8F0;padding-bottom:12px;margin-bottom:12px;">
                <div style="font-family:Georgia,serif;font-size:26px;font-weight:700;color:#0A3D62;">Global &amp; Tech Watch</div>
            </div>
            <table role="presentation" width="100%" cellspacing="0" cellpadding="0">{_numbered_rows(data.get('global_tech_watch', []))}</table>
        </td></tr>
        <tr><td height="20"></td></tr>

        <!-- CARD 4: GEOPOLITICAL OUTLOOK -->
        <tr><td style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:12px;padding:26px;">
            <div style="border-bottom:1px solid #E2E8F0;padding-bottom:12px;margin-bottom:12px;">
                <div style="font-family:Georgia,serif;font-size:26px;font-weight:700;color:#0A3D62;">Geopolitical Outlook</div>
            </div>
            <table role="presentation" width="100%" cellspacing="0" cellpadding="0">{_numbered_rows(data.get('geopolitical_outlook', []))}</table>
        </td></tr>
        <tr><td height="20"></td></tr>

        <!-- CARD 5: THE DATA POINT -->
        <tr><td align="center" style="background:#0A3D62;border-radius:12px;padding:30px;color:#FFFFFF;">
            <div style="font-family:Georgia,serif;font-size:24px;font-weight:700;color:#FFFFFF;">The Data Point</div>
            <div style="font-size:56px;font-weight:700;color:#FFFFFF;margin:10px 0;">{_esc(dp.get('hero_number'))}</div>
            <div style="font-size:15px;line-height:1.6;color:#E0F2FE;max-width:520px;">{_esc(dp.get('context'))}</div>
        </td></tr>

        <!-- Footer -->
        <tr><td align="center" style="padding:20px 0;font-size:12px;color:#64748B;">
            Delivered automatically by <strong>Y-Knot &bull; The B-School Daily</strong>
        </td></tr>
    </table>
</td></tr>
</table>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# 3. Pixel-Perfect HTML -> PDF Converter (Headless Chrome / Chromium)
# ---------------------------------------------------------------------------

def _find_chrome_binary() -> Optional[str]:
    candidates = [
        os.environ.get("CHROME_BIN", ""),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        shutil.which("google-chrome") or "",
        shutil.which("google-chrome-stable") or "",
        shutil.which("chromium") or "",
        shutil.which("chromium-browser") or "",
    ]
    for path in candidates:
        if path and os.path.exists(path):
            return path
    return None


def html_to_pdf(html_path: str, pdf_path: str) -> bool:
    """Renders `html_path` into a print-ready PDF at `pdf_path` using Headless Chrome."""
    chrome = _find_chrome_binary()
    abs_html = Path(html_path).resolve()
    abs_pdf = Path(pdf_path).resolve()
    abs_pdf.parent.mkdir(parents=True, exist_ok=True)

    if chrome:
        file_url = abs_html.as_uri()
        for headless_flag in ("--headless=new", "--headless"):
            cmd = [
                chrome,
                headless_flag,
                "--disable-gpu",
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--no-pdf-header-footer",
                "--print-to-pdf-no-header",
                f"--print-to-pdf={abs_pdf}",
                file_url,
            ]
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
                if proc.returncode == 0 and abs_pdf.exists() and abs_pdf.stat().st_size > 5000:
                    return True
            except Exception as exc:
                print(f"[PDF] Chrome attempt ({headless_flag}) failed: {exc}")

    print("[PDF] Warning: Headless Chrome unavailable; PDF attachment could not be rendered.")
    return False
