import html
from typing import Any

_EDUQUEST_LOGO_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" width="160" height="44" viewBox="0 0 160 44" aria-label="EduQuest">
  <circle cx="18" cy="14" r="5" fill="#e11d48"/>
  <circle cx="28" cy="11" r="4" fill="#0d9488"/>
  <circle cx="35" cy="18" r="4" fill="#1e3a8a"/>
  <circle cx="13" cy="24" r="4" fill="#f59e0b"/>
  <text x="46" y="25" font-family="Arial, sans-serif" font-size="20" font-weight="800" fill="#1e3a8a">Edu</text>
  <text x="84" y="25" font-family="Arial, sans-serif" font-size="20" font-weight="800" fill="#dc2626">Quest</text>
  <text x="46" y="37" font-family="Arial, sans-serif" font-size="8.5" font-style="italic" fill="#0f766e">Reimagining Education</text>
</svg>
"""

_TRIANGLE_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" width="320" height="170" viewBox="0 0 320 170">
  <polygon points="160,18 45,152 275,152" fill="#f0fdfa" stroke="#0f172a" stroke-width="2"/>
  <text x="160" y="96" text-anchor="middle" font-family="Arial, sans-serif" font-size="12" font-weight="700" fill="#0f172a">Proven</text>
  <text x="160" y="114" text-anchor="middle" font-family="Arial, sans-serif" font-size="12" font-weight="700" fill="#0f766e">360° Approach</text>
</svg>
"""


def _esc(val: Any) -> str:
    return html.escape(str(val or ""))


def _format_any_html(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, str):
        return _esc(val)
    if isinstance(val, (int, float, bool)):
        return _esc(val)
    if isinstance(val, list):
        if not val:
            return ""
        if all(isinstance(x, (str, int, float, bool)) for x in val):
            return ", ".join(_esc(x) for x in val)
        return "<ul>" + "".join(f"<li>{_format_any_html(x)}</li>" for x in val) + "</ul>"
    if isinstance(val, dict):
        parts = []
        for k, v in val.items():
            if v is None or v == "" or v == []:
                continue
            parts.append(f"<strong>{_esc(str(k).replace('_', ' ').title())}:</strong> {_format_any_html(v)}")
        return " · ".join(parts)
    return _esc(val)


def _safe_link(url: Any, label: str = "Official Link") -> str:
    s = str(url or "").strip()
    if s.startswith("https://"):
        return f'<a href="{html.escape(s)}">{html.escape(label)}</a>'
    return '<span class="muted">Not found, check official page</span>'


def _build_v1_html(report: dict[str, Any], student_name: str) -> str:
    sections = report.get("sections") or {}
    version = report.get("version", 1)
    safe_name = _esc(student_name)

    def _li(items: list[Any]) -> str:
        if not items:
            return "<li>None listed</li>"
        return "".join(f"<li>{_esc(x)}</li>" for x in items)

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
            src_html = _safe_link(it.get("source_url"), str(it.get("source_url") or ""))
            cards.append(
                f"""
                <div class="card">
                  <strong>{_esc(it.get("name", ""))}</strong>
                  <div class="meta">
                    Deadline: {_esc(it.get("deadline", "Not found, check official page"))} |
                    Fee: {_esc(it.get("fee", "Not found, check official page"))} |
                    Eligibility: {_esc(it.get("eligibility", "Not found, check official page"))}
                  </div>
                  <p>{_esc(it.get("summary", ""))}</p>
                  <div class="meta">Verified on {_esc(it.get("verified_on", ""))} | Source: {src_html}</div>
                </div>
                """
            )
        opp_blocks.append(
            f"<h2>{_esc(label)}</h2>"
            + ("".join(cards) if cards else "<p class='muted'>No verified items in this section.</p>")
        )

    colleges_html = "".join(
        f"<div class='card'><strong>{_esc(c.get('name', ''))}</strong> "
        f"({_esc(c.get('tier', 'target'))}) — {_esc(c.get('notes', ''))}</div>"
        for c in (sections.get("colleges") or [])
        if isinstance(c, dict)
    ) or "<p class='muted'>No colleges listed.</p>"

    roadmap_html = "".join(
        f"<li><strong>{_esc(r.get('month', ''))}:</strong> "
        f"{_esc(r.get('step', ''))} — {_esc(r.get('how_to_achieve', ''))}</li>"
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
  <p><strong>Theory:</strong> {_esc(fo.get("theory", ""))}</p>
  <p><strong>Scope:</strong> {_esc(fo.get("scope", ""))}</p>
  <p><strong>Careers:</strong> {_esc(", ".join(str(c) for c in (fo.get("careers") or [])))}</p>
  <h2>Profile Analysis</h2>
  <p><strong>Your Strengths:</strong></p><ul>{_li(pa.get("strengths") or [])}</ul>
  <p><strong>Gaps for You to Address:</strong></p><ul>{_li(pa.get("gaps") or [])}</ul>
  <p>{_esc(pa.get("summary", ""))}</p>
  {"".join(opp_blocks)}
  <h2>Colleges</h2>
  {colleges_html}
  <h2>Roadmap</h2>
  <ul>{roadmap_html}</ul>
</body>
</html>"""


def _render_v_items_table(items: list[dict[str, Any]], empty_msg: str = "No verified opportunities found.") -> str:
    if not items:
        return f"<p class='muted'>{_esc(empty_msg)}</p>"
    rows_html = []
    for it in items:
        if not isinstance(it, dict):
            continue
        badge = _esc(it.get("deadline_badge") or "")
        badge_html = f" <span class='badge'>{badge}</span>" if badge else ""
        why_fits = _esc(it.get("why_it_fits_you") or it.get("relevance_reason") or "")
        why_html = f"<div class='meta'><strong>Why this fits you:</strong> {why_fits}</div>" if why_fits else ""
        rows_html.append(
            f"""
            <tr>
              <td><strong>{_esc(it.get("name", ""))}</strong><div class="meta">Verified on {_esc(it.get("verified_on", ""))}</div></td>
              <td>{_esc(it.get("summary", ""))}{why_html}</td>
              <td>{_esc(it.get("eligibility", "Not found, check official page"))}</td>
              <td>{_esc(it.get("deadline", "Not found, check official page"))}{badge_html}</td>
              <td>{_esc(it.get("fee", "Not found, check official page"))}</td>
              <td>{_safe_link(it.get("source_url"), "Official")}</td>
            </tr>
            """
        )
    return f"""
    <table>
      <thead>
        <tr>
          <th>Program / Resource</th>
          <th>Details</th>
          <th>Eligibility</th>
          <th>Deadline</th>
          <th>Fee</th>
          <th>Link</th>
        </tr>
      </thead>
      <tbody>{"".join(rows_html)}</tbody>
    </table>
    """


def _build_v2_html(report: dict[str, Any], student_name: str) -> str:
    sections_root = report.get("sections") or {}
    v2_map = sections_root.get("sections_v2") or {}
    order = sections_root.get("sections_order") or list(v2_map.keys())
    version = report.get("version", 1)

    cov = (v2_map.get("cover") or {}).get("payload") or {}
    first_name = _esc(cov.get("student_first_name") or student_name.split()[0] or "Student")
    grade_str = _esc(cov.get("grade") or "High School")
    field_str = _esc(cov.get("intended_field") or "Personalized Track")
    date_str = _esc(cov.get("date") or sections_root.get("generated_on") or "")

    toc_items = []
    body_blocks = []

    for idx, sec_id in enumerate(order, start=1):
        sec = v2_map.get(sec_id)
        if not isinstance(sec, dict) or sec.get("hidden"):
            continue
        title = str(sec.get("title") or sec_id)
        payload = sec.get("payload") if isinstance(sec.get("payload"), dict) else {}

        if sec_id == "cover":
            continue

        toc_items.append(f'<li><a href="#sec-{_esc(sec_id)}">{idx}. {_esc(title)}</a></li>')

        if sec_id == "eduquest_intro":
            tri = payload.get("triangle") or {}
            top = tri.get("top") or {}
            bl = tri.get("bottom_left") or {}
            br = tri.get("bottom_right") or {}
            inner = f"""
            <p>{_esc(payload.get("body", "")).replace(chr(10), "<br/>")}</p>
            <div class="tri-box">
              <div><strong>{_esc(top.get("label", "EXTRACURRICULARS"))}</strong>: {_esc(", ".join(top.get("points") or []))}</div>
              <div style="text-align:center; margin:8px 0;">{_TRIANGLE_SVG}</div>
              <div class="two-col">
                <div><strong>{_esc(bl.get("label", "COLLEGE"))}</strong><ul>{"".join(f"<li>{_esc(x)}</li>" for x in (bl.get("points") or []))}</ul></div>
                <div><strong>{_esc(br.get("label", "ACADEMIC PROFILE"))}</strong><ul>{"".join(f"<li>{_esc(x)}</li>" for x in (br.get("points") or []))}</ul></div>
              </div>
            </div>
            """
        elif sec_id == "field_overview_and_analysis":
            fo = payload.get("field_overview") or {}
            pa = payload.get("profile_analysis") or {}
            inner = f"""
            <h3>Field Overview</h3>
            <p><strong>Theory &amp; Foundations:</strong> {_esc(fo.get("theory", ""))}</p>
            <p><strong>Scope:</strong> {_esc(fo.get("scope", ""))}</p>
            <p><strong>Career Paths:</strong> {_esc(", ".join(str(c) for c in (fo.get("careers") or [])))}</p>
            <h3>Profile Analysis</h3>
            <p>{_esc(pa.get("summary", ""))}</p>
            <div class="two-col">
              <div><strong>Your Strengths</strong><ul>{"".join(f"<li>{_esc(x)}</li>" for x in (pa.get("strengths") or []))}</ul></div>
              <div><strong>Gaps to Address</strong><ul>{"".join(f"<li>{_esc(x)}</li>" for x in (pa.get("gaps") or []))}</ul></div>
            </div>
            """
        elif sec_id == "academic_roadmap_timeline":
            milestones = payload.get("milestones") or []
            tl_html = "".join(
                f"""
                <div class="tl-item">
                  <div class="tl-dot"></div>
                  <div><strong>{_esc(m.get("period", ""))}</strong> <span class="badge">{_esc(m.get("timing", "typical"))}</span></div>
                  <div class="meta">{_esc(m.get("focus") or " ".join(m.get("action_items") or []))}</div>
                </div>
                """
                for m in milestones
                if isinstance(m, dict)
            )
            inner = f"<p>{_esc(payload.get('intro', ''))}</p><div class='tl-wrap'>{tl_html}</div>"
        elif "items" in payload and isinstance(payload.get("items"), list):
            if sec_id == "colleges_and_scholarships":
                c_rows = []
                for c in payload.get("items") or []:
                    if not isinstance(c, dict):
                        continue
                    c_rows.append(
                        f"<tr><td><strong>{_esc(c.get('name'))}</strong></td><td>{_esc(c.get('tier', 'target')).upper()}</td>"
                        f"<td>{_esc(', '.join(c.get('scholarships') or []) or 'Check official page')}</td>"
                        f"<td>{_esc(c.get('notes'))}</td><td>{_safe_link(c.get('source_url'), 'Official')}</td></tr>"
                    )
                inner = (
                    f"<table><thead><tr><th>University</th><th>Tier</th><th>Scholarships</th><th>Notes</th><th>Link</th></tr></thead>"
                    f"<tbody>{''.join(c_rows)}</tbody></table>"
                    if c_rows
                    else f"<p class='muted'>{_esc(payload.get('empty_reason', 'No verified colleges yet.'))}</p>"
                )
            else:
                inner = _render_v_items_table(
                    payload.get("items") or [],
                    str(payload.get("empty_reason") or "No verified opportunities found."),
                )
                if payload.get("additional_notes"):
                    notes_li = "".join(
                        f"<li><strong>{_esc(n.get('name'))}:</strong> {_esc(n.get('note'))}</li>"
                        for n in payload["additional_notes"]
                        if isinstance(n, dict)
                    )
                    inner += f"<h4>Additional Notes</h4><ul>{notes_li}</ul>"
        elif "rows" in payload and isinstance(payload.get("rows"), list):
            rows = payload.get("rows") or []
            if rows:
                cols = list(rows[0].keys())
                head = "".join(f"<th>{_esc(c.replace('_', ' ').title())}</th>" for c in cols)
                trs = []
                for r in rows:
                    tds = "".join(
                        f"<td>{_esc(', '.join(r[c]) if isinstance(r.get(c), list) else r.get(c, ''))}</td>"
                        for c in cols
                    )
                    trs.append(f"<tr>{tds}</tr>")
                inner = f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(trs)}</tbody></table>"
            else:
                inner = "<p class='muted'>No ideas generated for this section.</p>"
        else:
            # Structured S or P narrative payload
            parts = []
            for k, v in payload.items():
                if k in ("headings", "title"):
                    continue
                if isinstance(v, str) and v.strip():
                    parts.append(f"<p>{_esc(v).replace(chr(10), '<br/>')}</p>")
                elif isinstance(v, list) and v:
                    parts.append("<ul>" + "".join(f"<li>{_format_any_html(x)}</li>" for x in v) + "</ul>")
                elif isinstance(v, dict) and v:
                    sub = "".join(
                        f"<li><strong>{_esc(sk.replace('_', ' ').title())}:</strong> {_format_any_html(sv)}</li>"
                        for sk, sv in v.items()
                    )
                    parts.append(f"<div><strong>{_esc(k.replace('_', ' ').title())}</strong><ul>{sub}</ul></div>")
            inner = "".join(parts)

        body_blocks.append(f'<section id="sec-{_esc(sec_id)}" class="sec"><h2>{idx}. {_esc(title)}</h2>{inner}</section>')

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  @page {{
    size: A4;
    margin: 18mm 14mm 18mm 14mm;
    @bottom-left {{ content: "EduQuest: Reimagining Education"; font-size: 9px; color: #475569; }}
    @bottom-right {{ content: "Page " counter(page) " of " counter(pages); font-size: 9px; color: #475569; }}
  }}
  body {{ font-family: Arial, Helvetica, sans-serif; color: #0f172a; margin: 0; line-height: 1.45; font-size: 11px; }}
  .frame {{ border: 2px solid #0f172a; padding: 14px; }}
  .cover {{ background: linear-gradient(180deg, #d7f0f4 0%, #f8fafc 100%); min-height: 245mm; padding: 28px; border: 3px double #0f172a; text-align: center; page-break-after: always; display: flex; flex-direction: column; justify-content: space-between; }}
  .cover h1 {{ font-size: 28px; letter-spacing: 0.5px; color: #0f172a; margin-top: 24px; }}
  .cover-meta {{ background: #ffffff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; margin: 20px auto; width: 80%; text-align: left; }}
  .header-bar {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 2px solid #1e3a8a; padding-bottom: 6px; margin-bottom: 14px; }}
  .toc {{ page-break-after: always; border: 1px solid #cbd5e1; padding: 16px; border-radius: 6px; }}
  .toc ul {{ columns: 2; list-style: none; padding: 0; }}
  .toc li {{ margin-bottom: 5px; }}
  .toc a {{ color: #1e3a8a; text-decoration: none; }}
  h2 {{ font-size: 14px; color: #1e3a8a; border-bottom: 1.5px solid #cbd5e1; padding-bottom: 4px; margin-top: 18px; page-break-after: avoid; }}
  h3 {{ font-size: 12px; color: #0f766e; margin: 10px 0 4px; }}
  table {{ width: 100%; border-collapse: collapse; margin: 8px 0 12px; font-size: 10px; }}
  thead {{ display: table-header-group; }}
  tr {{ page-break-inside: avoid; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 6px; text-align: left; vertical-align: top; }}
  th {{ background: #f1f5f9; color: #0f172a; }}
  .badge {{ display: inline-block; background: #e0f2fe; color: #0369a1; border-radius: 4px; padding: 1px 5px; font-size: 9px; font-weight: 700; }}
  .two-col {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }}
  .tri-box {{ border: 1px solid #cbd5e1; padding: 10px; border-radius: 6px; margin-top: 8px; }}
  .tl-wrap {{ border-left: 3px solid #0d9488; padding-left: 14px; margin: 10px 0; }}
  .tl-item {{ margin-bottom: 10px; position: relative; page-break-inside: avoid; }}
  .tl-dot {{ width: 9px; height: 9px; background: #1e3a8a; border-radius: 50%; position: absolute; left: -20px; top: 3px; }}
  .meta {{ font-size: 9.5px; color: #475569; }}
  .muted {{ color: #64748b; font-style: italic; }}
  .sec {{ margin-bottom: 14px; }}
</style>
</head>
<body>
  <div class="cover">
    <div>
      {_EDUQUEST_LOGO_SVG}
      <h1>THE ULTIMATE GUIDE TO<br/>PROFILE BUILDING</h1>
      <p style="color:#0f766e; font-weight:700;">1-to-1 Personalized Profile Building &amp; College Consulting</p>
    </div>
    <div class="cover-meta">
      <div><strong>Prepared for:</strong> {first_name}</div>
      <div><strong>Grade:</strong> {grade_str}</div>
      <div><strong>Intended Field:</strong> {field_str}</div>
      <div><strong>Generated on:</strong> {date_str} (Version {version})</div>
    </div>
    <div class="meta">EduQuest: Reimagining Education</div>
  </div>

  <div class="header-bar">
    <div>{_EDUQUEST_LOGO_SVG}</div>
    <div class="meta">Ultimate Guide to Profile Building · {first_name}</div>
  </div>

  <div class="toc">
    <h2>Table of Contents</h2>
    <ul>{"".join(toc_items)}</ul>
  </div>

  <div class="frame">
    {"".join(body_blocks)}
  </div>
</body>
</html>"""


def build_report_html(report: dict[str, Any], student_name: str = "Your") -> str:
    """Render a clean, branded, XSS-safe HTML document for Playwright PDF export."""
    sections = report.get("sections") or {}
    if isinstance(sections, dict) and (sections.get("schema_version") == 2 or sections.get("sections_v2")):
        return _build_v2_html(report, student_name=student_name)
    return _build_v1_html(report, student_name=student_name)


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
