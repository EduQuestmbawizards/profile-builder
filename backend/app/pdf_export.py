import html
from typing import Any


def build_report_html(report: dict[str, Any], student_name: str = "Your") -> str:
    """Render a clean, branded, XSS-safe HTML document for Playwright PDF export."""
    sections = report.get("sections") or {}
    version = report.get("version", 1)
    safe_name = html.escape(student_name)

    def _li(items: list[Any]) -> str:
        if not items:
            return "<li>None listed</li>"
        return "".join(f"<li>{html.escape(str(x))}</li>" for x in items)

    fo = sections.get("field_overview") or {}
    pa = sections.get("profile_analysis") or {}

    opp_blocks = []
    for key, label in [
        ("competitions", "Competitions"),
        ("internships", "Internships"),
        ("summer_programs", "Summer Programs & Courses"),
        ("projects_and_research", "Projects & Research"),
    ]:
        items = sections.get(key) or []
        cards = []
        for it in items:
            if not isinstance(it, dict):
                continue
            src = str(it.get("source_url") or "")
            src_html = (
                f'<a href="{html.escape(src)}">{html.escape(src)}</a>'
                if src.startswith("https://")
                else "Not announced / not found"
            )
            cards.append(
                f"""
                <div class="card">
                  <strong>{html.escape(str(it.get("name", "")))}</strong>
                  <div class="meta">
                    Deadline: {html.escape(str(it.get("deadline", "Not announced / not found")))} |
                    Fee: {html.escape(str(it.get("fee", "Not announced / not found")))} |
                    Eligibility: {html.escape(str(it.get("eligibility", "Not announced / not found")))}
                  </div>
                  <p>{html.escape(str(it.get("summary", "")))}</p>
                  <div class="meta">Verified on {html.escape(str(it.get("verified_on", "")))} | Source: {src_html}</div>
                </div>
                """
            )
        opp_blocks.append(
            f"<h2>{html.escape(label)}</h2>"
            + ("".join(cards) if cards else "<p class='muted'>No verified items in this section.</p>")
        )

    colleges_html = "".join(
        f"<div class='card'><strong>{html.escape(str(c.get('name', '')))}</strong> "
        f"({html.escape(str(c.get('tier', 'target')))}) — {html.escape(str(c.get('notes', '')))}</div>"
        for c in (sections.get("colleges") or [])
        if isinstance(c, dict)
    ) or "<p class='muted'>No colleges listed.</p>"

    roadmap_html = "".join(
        f"<li><strong>{html.escape(str(r.get('month', '')))}:</strong> "
        f"{html.escape(str(r.get('step', '')))} — {html.escape(str(r.get('how_to_achieve', '')))}</li>"
        for r in (sections.get("roadmap") or [])
        if isinstance(r, dict)
    ) or "<li>No roadmap steps listed.</li>"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  body {{ font-family: Arial, sans-serif; color: #0f172a; margin: 32px; line-height: 1.5; }}
  .brand {{ border-bottom: 2px solid #0f172a; padding-bottom: 12px; margin-bottom: 20px; }}
  .brand h1 {{ margin: 0; font-size: 22px; }}
  .muted {{ color: #64748b; font-size: 12px; }}
  h2 {{ font-size: 16px; margin-top: 22px; border-bottom: 1px solid #e2e8f0; padding-bottom: 4px; }}
  .card {{ border: 1px solid #e2e8f0; border-radius: 6px; padding: 10px 12px; margin-bottom: 10px; }}
  .meta {{ font-size: 11px; color: #475569; margin: 4px 0; }}
</style>
</head>
<body>
  <div class="brand">
    <h1>AI Profile Builder — Personalized Report</h1>
    <div class="muted">Prepared for {safe_name} · Version {version}</div>
  </div>
  <h2>Field Overview</h2>
  <p><strong>Theory:</strong> {html.escape(str(fo.get("theory", "")))}</p>
  <p><strong>Scope:</strong> {html.escape(str(fo.get("scope", "")))}</p>
  <p><strong>Careers:</strong> {html.escape(", ".join(str(c) for c in (fo.get("careers") or [])))}</p>

  <h2>Profile Analysis</h2>
  <p><strong>Your Strengths:</strong></p><ul>{_li(pa.get("strengths") or [])}</ul>
  <p><strong>Gaps for You to Address:</strong></p><ul>{_li(pa.get("gaps") or [])}</ul>
  <p>{html.escape(str(pa.get("summary", "")))}</p>

  {"".join(opp_blocks)}

  <h2>Colleges</h2>
  {colleges_html}

  <h2>Roadmap</h2>
  <ul>{roadmap_html}</ul>
</body>
</html>"""


def render_report_pdf(report: dict[str, Any], student_name: str = "You") -> bytes:
    """Render report HTML to PDF bytes using Playwright Chromium."""
    from playwright.sync_api import sync_playwright

    html_str = build_report_html(report, student_name=student_name)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.set_content(html_str, wait_until="load")
            return page.pdf(format="A4", print_background=True)
        finally:
            browser.close()
