import base64
import html
from pathlib import Path
from typing import Any


def _load_eduquest_logo_tag(height_px: int = 44) -> str:
    """Embed the official EduQuest PNG logo as base64 so Playwright never misses it."""
    candidates = [
        Path(__file__).resolve().parents[2] / "frontend" / "public" / "eduquest-logo.png",
        Path(r"d:\profile-builder\frontend\public\eduquest-logo.png"),
    ]
    for p in candidates:
        if p.exists():
            b64 = base64.b64encode(p.read_bytes()).decode("ascii")
            return (
                f'<img src="data:image/png;base64,{b64}" '
                f'alt="EduQuest — Reimagining Education" '
                f'style="height:{height_px}px;width:auto;display:block;object-fit:contain;" />'
            )
    return '<span style="font-weight:800;font-size:18px;color:#1e3a8a;">Edu<span style="color:#dc2626;">Quest</span></span>'


_COVER_ILLUSTRATION_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" width="240" height="135" viewBox="0 0 260 150">
  <rect x="40" y="96" width="180" height="12" rx="3" fill="#1e3a8a"/>
  <rect x="52" y="80" width="156" height="16" rx="3" fill="#0d9488"/>
  <rect x="64" y="64" width="132" height="16" rx="3" fill="#2563eb"/>
  <polygon points="130,18 68,46 130,70 192,46" fill="#0f172a"/>
  <polygon points="130,24 80,46 130,64 180,46" fill="#1e40af"/>
  <line x1="192" y1="46" x2="192" y2="76" stroke="#f59e0b" stroke-width="3"/>
  <circle cx="192" cy="78" r="4" fill="#f59e0b"/>
  <circle cx="32" cy="40" r="6" fill="#fbbf24"/>
  <circle cx="228" cy="36" r="5" fill="#e11d48"/>
</svg>
"""

_EDUQUEST_LOGO_SVG = _load_eduquest_logo_tag(42)

_TRIANGLE_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" width="320" height="170" viewBox="0 0 320 170">
  <polygon points="160,18 45,152 275,152" fill="#f0fdfa" stroke="#0f172a" stroke-width="2"/>
  <text x="160" y="96" text-anchor="middle" font-family="Arial, sans-serif" font-size="12" font-weight="700" fill="#0f172a">Proven</text>
  <text x="160" y="114" text-anchor="middle" font-family="Arial, sans-serif" font-size="12" font-weight="700" fill="#0f766e">360° Approach</text>
</svg>
"""


_HIDDEN_KEYS = {"profile_link", "why_you", "assumed", "_failed", "_error"}
_FRIENDLY_LABELS = {
    "a1_early_preview": "Early Preview of College Applications",
    "a2_solidify_extracurricular": "Solidifying Current Extracurriculars",
    "a3_new_verticals": "Creating New Verticals",
    "b1_sat_act_primer": "SAT / ACT Preparation Primer",
    "b2_ap_or_equivalent": "AP & Equivalent Rigour",
    "b3_extracurricular_binder": "Extracurricular Binder",
    "c1_focusing_grades": "Focusing on School Grades",
    "c2_external_academic_growth": "External Academic Growth",
    "c3_high_school_transition": "High-School Transition",
}


def _friendly_label(raw_key: str) -> str:
    if raw_key in _FRIENDLY_LABELS:
        return _FRIENDLY_LABELS[raw_key]
    import re as _re
    cleaned = _re.sub(r"^[a-c]\d+_", "", str(raw_key), flags=_re.I).replace("_", " ").strip()
    return cleaned.title()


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
            if str(k) in _HIDDEN_KEYS or v is None or v == "" or v == []:
                continue
            parts.append(f"<strong>{_esc(_friendly_label(str(k)))}:</strong> {_format_any_html(v)}")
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
  {_safe_cds_html(report.get("student_id"))}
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
                cols = [c for c in rows[0].keys() if c not in _HIDDEN_KEYS]
                head = "".join(f"<th>{_esc(_friendly_label(c))}</th>" for c in cols)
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
                if k in ("headings", "title") or k in _HIDDEN_KEYS:
                    continue
                if isinstance(v, str) and v.strip():
                    parts.append(f"<p>{_esc(v).replace(chr(10), '<br/>')}</p>")
                elif isinstance(v, list) and v:
                    parts.append("<ul>" + "".join(f"<li>{_format_any_html(x)}</li>" for x in v) + "</ul>")
                elif isinstance(v, dict) and v:
                    sub = "".join(
                        f"<li><strong>{_esc(_friendly_label(str(sk)))}:</strong> {_format_any_html(sv)}</li>"
                        for sk, sv in v.items()
                        if str(sk) not in _HIDDEN_KEYS
                    )
                    parts.append(f"<div><strong>{_esc(_friendly_label(str(k)))}</strong><ul>{sub}</ul></div>")
            inner = "".join(parts)

        body_blocks.append(f'<section id="sec-{_esc(sec_id)}" class="sec"><h2>{idx}. {_esc(title)}</h2>{inner}</section>')

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  @page {{
    size: A4;
    margin: 14mm 12mm 16mm 12mm;
    @bottom-left {{ content: "EduQuest: Reimagining Education"; font-size: 9px; color: #475569; }}
    @bottom-right {{ content: "Page " counter(page) " of " counter(pages); font-size: 9px; color: #475569; }}
  }}
  body {{ font-family: Arial, Helvetica, sans-serif; color: #0f172a; margin: 0; line-height: 1.5; font-size: 11px; }}
  .frame {{ border: 1.5px solid #000000; padding: 3px; }}
  .frame-inner {{ border: 1px solid #000000; padding: 14px 16px; }}
  .cover {{ background: #e0f2fe; min-height: 252mm; padding: 4px; border: 1.5px solid #000000; page-break-after: always; }}
  .cover-inner {{ border: 1px solid #000000; min-height: 242mm; padding: 26px; text-align: center; display: flex; flex-direction: column; justify-content: space-between; }}
  .cover h1 {{ font-size: 30px; letter-spacing: 0.4px; color: #0f172a; margin: 18px 0 10px; }}
  .cover-meta {{ background: #ffffff; border: 1px solid #94a3b8; border-radius: 8px; padding: 14px 18px; margin: 18px auto; width: 78%; text-align: left; font-size: 12px; line-height: 1.7; }}
  .header-bar {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 2px solid #1e3a8a; padding-bottom: 8px; margin-bottom: 14px; }}
  .toc {{ page-break-after: always; border: 1.5px solid #000000; padding: 3px; }}
  .toc-inner {{ border: 1px solid #000000; padding: 18px; }}
  .toc ul {{ columns: 2; list-style: none; padding: 0; }}
  .toc li {{ margin-bottom: 6px; font-size: 11px; }}
  .toc a {{ color: #1e3a8a; text-decoration: none; font-weight: 600; }}
  h2 {{ font-size: 13.5px; color: #0f172a; text-transform: uppercase; text-decoration: underline; text-underline-offset: 4px; margin: 18px 0 8px; page-break-after: avoid; break-after: avoid; }}
  h3 {{ font-size: 11.5px; color: #0f766e; margin: 10px 0 4px; page-break-after: avoid; break-after: avoid; }}
  table {{ width: 100%; border-collapse: collapse; margin: 8px 0 12px; font-size: 10px; }}
  thead {{ display: table-header-group; }}
  tr {{ page-break-inside: avoid; break-inside: avoid; }}
  th, td {{ border: 1px solid #334155; padding: 6px; text-align: left; vertical-align: top; }}
  th {{ background: #f1f5f9; color: #0f172a; font-weight: 700; }}
  .badge {{ display: inline-block; background: #e0f2fe; color: #0369a1; border-radius: 4px; padding: 1px 5px; font-size: 9px; font-weight: 700; }}
  .two-col {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }}
  .tri-box {{ border: 1px solid #94a3b8; background: #f8fafc; padding: 10px; border-radius: 6px; margin-top: 8px; page-break-inside: avoid; }}
  .tl-wrap {{ background: #fef9c3; border: 1px solid #fcd34d; border-radius: 6px; padding: 12px 14px 12px 26px; margin: 10px 0; }}
  .tl-item {{ margin-bottom: 10px; position: relative; border-left: 2px solid #0f172a; padding-left: 12px; page-break-inside: avoid; }}
  .tl-dot {{ width: 9px; height: 9px; background: #1e3a8a; border-radius: 50%; position: absolute; left: -6px; top: 3px; }}
  .meta {{ font-size: 9.5px; color: #475569; }}
  .muted {{ color: #64748b; font-style: italic; }}
  .sec {{ margin-bottom: 16px; }}
</style>
</head>
<body>
  <div class="cover">
    <div class="cover-inner">
      <div>
        <div style="text-align:left; margin-bottom:24px;">{_load_eduquest_logo_tag(54)}</div>
        <div style="font-size:10px; font-weight:700; letter-spacing:2px; color:#1e3a8a; text-transform:uppercase;">EduQuest Mentorship Services</div>
        <h1>THE ULTIMATE GUIDE TO<br/>PROFILE BUILDING</h1>
        <p style="color:#0f766e; font-weight:700; font-size:13px;">1-to-1 Personalized Profile Building &amp; College Consulting</p>
        <div style="margin:24px auto;">{_COVER_ILLUSTRATION_SVG}</div>
      </div>
      <div class="cover-meta">
        <div><strong>Prepared for:</strong> {first_name}</div>
        <div><strong>Grade:</strong> {grade_str}</div>
        <div><strong>Intended Field:</strong> {field_str}</div>
        <div><strong>Generated on:</strong> {date_str} (Version {version})</div>
      </div>
      <div class="meta">EduQuest: Reimagining Education</div>
    </div>
  </div>

  <div class="toc">
    <div class="toc-inner">
      <div class="header-bar">
        <div>{_load_eduquest_logo_tag(36)}</div>
        <div class="meta">Ultimate Guide to Profile Building · {first_name}</div>
      </div>
      <h2>Table of Contents</h2>
      <ul>{"".join(toc_items)}</ul>
    </div>
  </div>

  <div class="frame">
    <div class="frame-inner">
      <div class="header-bar">
        <div>{_load_eduquest_logo_tag(34)}</div>
        <div class="meta">Prepared for {first_name} · Version {version}</div>
      </div>
      {"".join(body_blocks)}
      {_safe_cds_html(report.get("student_id"))}
    </div>
  </div>
</body>
</html>"""


def _safe_cds_html(student_id: Any) -> str:
    if not student_id:
        return ""
    try:
        from app.llm.cds import cds_html

        return cds_html(str(student_id))
    except Exception:
        return ""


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


def _planner_item_rows_html(items: list[dict[str, Any]]) -> str:
    out: list[str] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        url = str(it.get("source_url") or "")
        link_html = (
            f'<a href="{_esc(url)}" style="color:#0D7377;">Official source</a>'
            if url.startswith(("http://", "https://"))
            else "None"
        )
        confirmed = it.get("confirmed_fields") or []
        cf_html = f"<div style='font-size:10px;color:#0f766e;'>Confirmed: {_esc(', '.join(str(x) for x in confirmed))}</div>" if confirmed else ""
        status = _esc(str(it.get("verification_status") or "unverified").replace("_", " "))
        elig = _esc(it.get("eligibility") or "Unknown — check official page")
        out.append(
            "<tr>"
            f"<td><strong>{_esc(it.get('name'))}</strong></td>"
            f"<td>{_esc(it.get('category'))}</td>"
            f"<td>{elig}</td>"
            f"<td>{_esc(it.get('deadline_text') or 'Not verified')}</td>"
            f"<td>{_esc(status)}{cf_html}{link_html}</td>"
            "</tr>"
        )
    return "".join(out) or "<tr><td colspan='5' style='color:#64748b;'>No verified entries yet.</td></tr>"


def build_planner_html(planner_row: dict[str, Any]) -> str:
    """Render all 7 tabs of EduQuest Elite Planner as print-ready A4 HTML."""
    c = planner_row.get("content") or {}
    logo_html = _load_eduquest_logo_tag(34)
    name = _esc(c.get("student_first_name") or "Student")
    cls = _esc(c.get("student_class") or "")
    grad = _esc(c.get("expected_graduation_year") or "")
    roadmap = _esc(c.get("roadmap_title") or "Profile Roadmap")
    year = _esc(c.get("opportunity_year") or "")
    formula = _esc(c.get("pathway_formula") or "")
    status = _esc(str(planner_row.get("status") or "pending_approval").replace("_", " "))

    ov = c.get("overview") or {}
    strengths_html = "".join(
        f"<div class='card'><h4>{_esc(s.get('category'))}</h4><ul>"
        + "".join(f"<li>{_esc(b)}</li>" for b in (s.get("bullets") or []))
        + (f"<li style='color:#64748b;'>{_esc(s.get('suggestion'))}</li>" if s.get("is_empty") and s.get("suggestion") else "")
        + "</ul></div>"
        for s in (ov.get("strengths") or [])
        if isinstance(s, dict)
    )
    gaps_html = "".join(
        f"<div class='card'><h4>{_esc(g.get('number'))}. {_esc(g.get('title'))}</h4><p>{_esc(g.get('body'))}</p></div>"
        for g in (ov.get("gaps") or [])
        if isinstance(g, dict)
    )
    strat = ov.get("strategic_opportunity") or {}

    comp_groups = ((c.get("competitions") or {}).get("groups") or {})
    comp_html = "".join(
        f"<h3>{_esc(grp)}</h3><table><thead><tr><th>Competition</th><th>Category</th><th>Eligibility</th><th>Deadline</th><th>Verification</th></tr></thead>"
        f"<tbody>{_planner_item_rows_html(items)}</tbody></table>"
        for grp, items in comp_groups.items()
        if isinstance(items, list)
    ) or "<p>No competitions recorded yet.</p>"

    enr_html = (
        "<table><thead><tr><th>Program</th><th>Category</th><th>Eligibility</th><th>Deadline</th><th>Verification</th></tr></thead>"
        f"<tbody>{_planner_item_rows_html(c.get('enrichment') or [])}</tbody></table>"
    )
    sum_html = (
        "<table><thead><tr><th>Programme</th><th>Category</th><th>Eligibility</th><th>Deadline</th><th>Verification</th></tr></thead>"
        f"<tbody>{_planner_item_rows_html(c.get('summer') or [])}</tbody></table>"
    )

    ds = c.get("data_science") or {}
    ai = c.get("ai_ml") or {}
    fl = c.get("flagship") or {}

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/>
<style>
  @page {{ size: A4; margin: 14mm; }}
  body {{ font-family: Inter, Arial, sans-serif; color: #1e293b; font-size: 11px; line-height: 1.45; }}
  .hero {{ background: linear-gradient(135deg, #0f172a, #1B365D); color: #fff; padding: 16px 20px; border-radius: 12px; margin-bottom: 14px; display: flex; justify-content: space-between; align-items: center; }}
  .hero h1 {{ margin: 4px 0; font-size: 20px; }}
  .badge {{ background: #fef3c7; color: #92400e; padding: 2px 8px; border-radius: 99px; font-size: 9px; font-weight: 700; text-transform: uppercase; }}
  section {{ page-break-inside: avoid; border: 1px solid #e2e8f0; border-radius: 10px; padding: 12px 14px; margin-bottom: 12px; }}
  h2 {{ color: #1B365D; border-bottom: 2px solid #14b8a6; padding-bottom: 4px; margin: 0 0 8px 0; font-size: 14px; }}
  h3 {{ color: #0f766e; font-size: 12px; margin: 10px 0 4px 0; }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }}
  .card {{ background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 8px 10px; }}
  .card h4 {{ margin: 0 0 4px 0; color: #1B365D; font-size: 11px; }}
  .callout {{ background: #f0fdfa; border-left: 4px solid #14b8a6; padding: 8px 12px; border-radius: 6px; margin: 8px 0; }}
  table {{ width: 100%; border-collapse: collapse; margin: 6px 0; font-size: 10px; }}
  th {{ background: #e2e8f0; color: #1B365D; text-align: left; padding: 5px 6px; border: 1px solid #cbd5e1; }}
  td {{ padding: 5px 6px; border: 1px solid #e2e8f0; vertical-align: top; }}
  tr {{ page-break-inside: avoid; }}
  .page-break {{ page-break-before: always; }}
  footer {{ margin-top: 12px; font-size: 9px; color: #64748b; text-align: center; }}
</style></head><body>
  <div class="hero">
    <div>
      <div style="font-size:10px;letter-spacing:0.08em;text-transform:uppercase;color:#5eead4;">EduQuest Elite Planner &bull; Master Hub</div>
      <h1>{name} &mdash; {roadmap}</h1>
      <div style="font-size:11px;color:#cbd5e1;">{cls} &bull; Class of {grad} &bull; {year} opportunities &bull; <span class="badge">{status}</span></div>
      <div style="margin-top:4px;font-size:11px;color:#99f6e4;font-weight:600;">{formula}</div>
    </div>
    <div style="background:#fff;padding:6px 10px;border-radius:8px;">{logo_html}</div>
  </div>

  <section><h2>1. Overview &amp; Profile</h2>
    <h3>Current Strengths</h3><div class="grid">{strengths_html}</div>
    <h3>Gap Analysis</h3><p>{_esc(ov.get('gap_intro'))}</p><div class="grid">{gaps_html}</div>
    <div class="callout"><strong>{_esc(strat.get('formula'))}</strong> &mdash; {_esc(strat.get('spike_title'))}<br/><em>&ldquo;{_esc(strat.get('takeaway_quote'))}&rdquo;</em></div>
  </section>

  <section class="page-break"><h2>2. Competitions</h2>{comp_html}</section>
  <section><h2>3. Academic Enrichment</h2>{enr_html}</section>
  <section class="page-break"><h2>4. Summer {year} &amp; Scorecard</h2>{sum_html}</section>

  <section class="page-break"><h2>5. {_esc(ds.get('title') or 'Data Science')}</h2>
    <div class="callout"><strong>Strong statement:</strong> {_esc(ds.get('strong_statement'))}</div>
    {('<h3>Now &amp; Where It Is Heading</h3><ul>' + ''.join(f'<li>{_esc(b)}</li>' for b in (ds.get('current_and_future_landscape') or [])) + '</ul>') if ds.get('current_and_future_landscape') else ''}
    {('<h3>Benefits</h3><ul>' + ''.join(f'<li>{_esc(b)}</li>' for b in (ds.get('benefits_for_student') or [])) + '</ul>') if ds.get('benefits_for_student') else ''}
    {('<h3>Core Field Skills</h3><ul>' + ''.join(f'<li>{_esc(b)}</li>' for b in (ds.get('core_field_skills') or [])) + '</ul>') if ds.get('core_field_skills') else ''}
    <ul>{''.join(f'<li>{_esc(b)}</li>' for b in (ds.get('future_facing_bullets') or []))}</ul>
    <p><em>{_esc(ds.get('narrative_quote'))}</em></p>
    {(f"<p>{_esc(ds.get('closing_message'))}</p>") if ds.get('closing_message') else ''}
  </section>

  <section><h2>6. {_esc(ai.get('title') or 'AI/ML')}</h2>
    <div class="callout"><strong>Strong framing:</strong> {_esc(ai.get('strong_framing'))}</div>
    {('<h3>Now &amp; Where It Is Heading</h3><ul>' + ''.join(f'<li>{_esc(b)}</li>' for b in (ai.get('current_and_future_landscape') or [])) + '</ul>') if ai.get('current_and_future_landscape') else ''}
    {('<h3>Benefits</h3><ul>' + ''.join(f'<li>{_esc(b)}</li>' for b in (ai.get('benefits_for_student') or [])) + '</ul>') if ai.get('benefits_for_student') else ''}
    {('<h3>Core Field Skills</h3><ul>' + ''.join(f'<li>{_esc(b)}</li>' for b in (ai.get('core_field_skills') or [])) + '</ul>') if ai.get('core_field_skills') else ''}
    <ul>{''.join(f'<li>{_esc(b)}</li>' for b in (ai.get('application_bullets') or []))}</ul>
    <p><em>{_esc(ai.get('narrative_quote'))}</em></p>
    {(f"<p>{_esc(ai.get('closing_message'))}</p>") if ai.get('closing_message') else ''}
  </section>

  <section><h2>7. Flagship Project &amp; Outcomes</h2>
    <p><strong>Recommendation:</strong> {_esc(fl.get('recommendation'))}</p>
    <div class="grid">
      <div class="card"><h4>{_esc(fl.get('option_1_title'))}</h4><p>{_esc(fl.get('option_1_body'))}</p></div>
      <div class="card"><h4>{_esc(fl.get('option_2_title'))}</h4><p>{_esc(fl.get('option_2_body'))}</p></div>
    </div>
    <h3>Outcomes Checklist</h3>
    <ul>{''.join(f'<li>{_esc(o)}</li>' for o in (fl.get('outcomes_checklist') or []))}</ul>
  </section>
  {''.join(
      f"<section class='page-break'><h2>{_esc(t.get('title'))} (Custom Tab)</h2>"
      f"<table><thead><tr><th>Name</th><th>Category</th><th>Eligibility</th><th>Deadline</th><th>Verification</th></tr></thead>"
      f"<tbody>{_planner_item_rows_html(t.get('items') or [])}</tbody></table></section>"
      for t in (c.get("custom_tabs") or [])
      if isinstance(t, dict)
  )}
  <footer>EduQuest Elite Planner &mdash; {name}{f" &bull; Last verification: {_esc(c.get('last_verified_at'))}" if c.get('last_verified_at') else ""}</footer>
</body></html>"""


def render_planner_pdf(planner_row: dict[str, Any]) -> bytes:
    """Render all 7 tabs of the Elite Planner to A4 PDF bytes via Playwright Chromium."""
    from playwright.sync_api import sync_playwright

    html_str = build_planner_html(planner_row)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.set_content(html_str, wait_until="load")
            return page.pdf(format="A4", print_background=True)
        finally:
            browser.close()
