import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.config import get_settings
from app.llm.cds import (
    _download,
    _extract,
    _extract_index_links,
    _factors,
    _parse_c8_policy,
    _parse_markdown_tables,
    _search,
    _sum_c1_subrows,
    cds_html,
    clean_college_name,
    key_of,
)
from app.pdf_export import build_report_html
from tests.conftest import create_auth_user, make_jwt


def _uid() -> str:
    return str(uuid.uuid4())


def test_cds_quote_verification():
    settings = get_settings()
    doc = (
        "C1. First-Time, First-Year Students: Total men who applied: 25,000. "
        "Total women who applied: 27,000. Total applied: 52,000. "
        "C9. SAT Composite 25th-75th: 1500-1560. C14. Regular closing date: January 2."
    )
    mock_llm = {
        "applicants": {
            "value": "52,000",
            "quote": "Total applied: 52,000.",
        },
        "deadline": {
            "value": "January 15",  # mismatch against quote
            "quote": "Regular closing date: January 2.",
        },
        "sat_composite": {
            "value": "1500-1560",
            "quote": "C9. SAT Composite 25th-75th: 1500-1560.",
        },
        "app_fee": {
            "value": "$80",
            "quote": "Application fee is $80",  # not in doc
        },
    }
    with patch("app.llm.cds.call_gemini_json", return_value=mock_llm):
        out = _extract("Yale University", doc, settings)

    assert out["applicants"] == "52,000"
    assert out["sat_composite"] == "1500-1560"
    assert "deadline" not in out
    assert "app_fee" not in out


def test_cds_c7_column_parsing():
    rows = [
        ["Rigor of secondary school record", "X", "", "", ""],
        ["Academic GPA", "X", "", "", ""],
        ["Standardized test scores", "", "", "X", ""],
        ["Application Essay", "", "X", "", ""],
        ["Class rank", "", "", "", "X"],
        ["Interview", "", "", "", ""],  # no mark -> ignored
        ["Volunteer work", "X", "X", "", ""],  # multiple marks -> ignored
        ["Short row", "X"],  # < 5 cols -> ignored
    ]
    factors = _factors(rows)
    assert factors == {
        "Rigor of secondary school record": "Very important",
        "Academic GPA": "Very important",
        "Standardized test scores": "Considered",
        "Application Essay": "Important",
        "Class rank": "Not considered",
    }


def test_cds_private_url_blocked_and_non_edu_allowed():
    with patch("app.llm.cds.httpx.stream") as mock_stream:
        assert _download("http://127.0.0.1/cds.pdf") is None
        assert _download("http://169.254.169.254/latest/meta-data/") is None
        assert _download("http://10.0.0.5/internal-cds.pdf") is None
        mock_stream.assert_not_called()

    settings = get_settings()
    non_edu_url = "https://ir.carnegiemellon-data.org/cds-2025-2026.pdf"
    sample_text = "Common Data Set 2025-2026\nCarnegie Mellon University\nC1. Total applied: 34,000."
    with (
        patch("app.llm.cds.tavily_search", return_value=[{"url": non_edu_url}]),
        patch("app.llm.cds.is_safe_public_url", return_value=True),
        patch("app.llm.cds._read", return_value=(sample_text, [], "direct_pdf")),
    ):
        found = _search("Carnegie Mellon", settings)
    assert found is not None
    assert found["url"] == non_edu_url
    assert found["year"] == "2025-26"


def test_cds_access_control_403_other_student(db_conn, client: TestClient):
    s1_id, s2_id, c_id = _uid(), _uid(), _uid()
    create_auth_user(db_conn, s1_id, "cds_s1@example.com")
    create_auth_user(db_conn, s2_id, "cds_s2@example.com")
    create_auth_user(db_conn, c_id, "cds_c@example.com")

    h1 = {"Authorization": f"Bearer {make_jwt(s1_id, 'cds_s1@example.com')}"}
    h2 = {"Authorization": f"Bearer {make_jwt(s2_id, 'cds_s2@example.com')}"}
    hc = {"Authorization": f"Bearer {make_jwt(c_id, 'cds_c@example.com')}"}

    assert client.post("/api/auth/bootstrap", json={"role": "student", "name": "S1", "is_minor": False}, headers=h1).status_code == 200
    assert client.post("/api/auth/bootstrap", json={"role": "student", "name": "S2", "is_minor": False}, headers=h2).status_code == 200
    assert client.post("/api/auth/bootstrap", json={"role": "counsellor", "name": "C1", "is_minor": False}, headers=hc).status_code == 200

    # Student 1 cannot access Student 2's CDS
    assert client.get(f"/api/students/{s2_id}/cds", headers=h1).status_code == 403
    assert client.post(f"/api/students/{s2_id}/cds", json={"college": "Yale University"}, headers=h1).status_code == 403

    # Unassigned counsellor cannot access Student 2's CDS
    assert client.get(f"/api/students/{s2_id}/cds", headers=hc).status_code == 403


def test_cds_api_and_pdf_export_integration(db_conn, client: TestClient):
    s_id = _uid()
    create_auth_user(db_conn, s_id, "cds_ok@example.com")
    headers = {"Authorization": f"Bearer {make_jwt(s_id, 'cds_ok@example.com')}"}
    assert client.post("/api/auth/bootstrap", json={"role": "student", "name": "Aarav", "is_minor": False}, headers=headers).status_code == 200

    yale_url = "https://oir.yale.edu/sites/default/files/cds_2025_2026.pdf"
    yale_text = (
        "Common Data Set 2025-2026\nYale University\n"
        "C1. Total applied: 57,465. Total admitted: 2,146.\n"
        "C9. SAT Composite: 1480-1560."
    )
    yale_rows = [
        ["Rigor of secondary school record", "X", "", "", ""],
        ["Academic GPA", "X", "", "", ""],
    ]
    llm_resp = {
        "applicants": {"value": "57,465", "quote": "Total applied: 57,465."},
        "admitted": {"value": "2,146", "quote": "Total admitted: 2,146."},
        "sat_composite": {"value": "1480-1560", "quote": "C9. SAT Composite: 1480-1560."},
    }
    with (
        patch("app.llm.cds.tavily_search", return_value=[{"url": yale_url}]),
        patch("app.llm.cds.is_safe_public_url", return_value=True),
        patch("app.llm.cds._read", return_value=(yale_text, yale_rows, "playwright_pdf")),
        patch("app.llm.cds.call_gemini_json", return_value=llm_resp),
        patch(
            "app.llm.cds._fetch_admissions_test_policy",
            return_value=("Test-optional through Fall 2026", "https://admissions.yale.edu/standardized-testing"),
        ),
    ):
        res = client.post(f"/api/students/{s_id}/cds", json={"college": "Yale University"}, headers=headers)

    assert res.status_code == 200
    body = res.json()
    assert body["college_name"] == "Yale University"
    assert body["year_label"] == "2025-26"
    assert body["data"]["acceptance_rate"] == "3.7%"
    assert body["data"]["factors"]["Academic GPA"] == "Very important"

    listed = client.get(f"/api/students/{s_id}/cds", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    html_out = cds_html(s_id)
    assert "<h2>Common Data Set</h2>" in html_out
    assert "Yale University" in html_out

    full_html = build_report_html(
        {
            "student_id": s_id,
            "version": 1,
            "sections": {
                "schema_version": 2,
                "sections_order": ["cover", "closing"],
                "sections_v2": {
                    "cover": {"title": "Cover", "payload": {"student_first_name": "Aarav"}},
                    "closing": {"title": "Closing", "payload": {"message": "Thanks EduQuest Team"}},
                },
            },
        },
        student_name="Aarav",
    )
    assert "<h2>Common Data Set</h2>" in full_html
    assert full_html.index("<h2>Common Data Set</h2>") < full_html.index("</body>")


def test_cds_c1_subrow_sum_markdown_c7_and_c8_checkbox():
    c1_md = """
    C1. First-time, first-year students:
    | Category | TOTAL |
    | Total first-time, first-year men who applied | 24951 |
    | Total first-time, first-year women who applied | 32540 |
    | Total first-time, first-year of another gender who applied | 20 |
    | Total first-time, first-year of unknown gender who applied | 6 |
    | Total first-time, first-year men who were admitted | 1136 |
    | Total first-time, first-year women who were admitted | 1091 |
    """
    summed = _sum_c1_subrows(c1_md)
    assert summed["applicants"] == "57,517"
    assert summed["admitted"] == "2,227"

    c7_md = """
    | Factor | Very Important | Important | Considered | Not Considered |
    | --- | --- | --- | --- | --- |
    | Rigor of secondary school record | ☒ | | | |
    | Standardized test scores | | | ☒ | |
    | Volunteer work | | | | ☒ |
    """
    rows = _parse_markdown_tables(c7_md)
    assert _factors(rows) == {
        "Rigor of secondary school record": "Very important",
        "Standardized test scores": "Considered",
        "Volunteer work": "Not considered",
    }

    c8_md = """
    C8: SAT and ACT Policies
    | Entrance Exams | Required to be considered for admission | Required for some | Recommended | Not required for admission, but considered if submitted | Not considered |
    | --- | --- | --- | --- | --- | --- |
    | SAT or ACT | ☐ | ☐ | ☐ | ☒ | ☐ |
    """
    assert _parse_c8_policy(c8_md) == "Not required for admission, but considered if submitted"

    with patch("app.llm.cds.is_safe_public_url", return_value=True):
        links = _extract_index_links(
            "https://oir.example.edu/cds",
            b'<a href="/files/cds_2017_18.pdf">Old</a><a href="/files/cds_2025_26.pdf">New</a>',
        )
    assert links[0].endswith("cds_2025_26.pdf")


def test_cds_name_cleanup_year_selection_and_remove(db_conn, client: TestClient):
    assert clean_college_name("Yale University 2024-25") == "Yale University"
    assert clean_college_name("Yale University (2025-2026)") == "Yale University"
    assert key_of("Yale University 2024-25") == "yale-university"

    settings = get_settings()
    old_url = "https://oir.yale.edu/cds_2024-25.pdf"
    new_url = "https://oir.yale.edu/cds_2025-26.pdf"
    with (
        patch("app.llm.cds.tavily_search", return_value=[{"url": old_url}, {"url": new_url}]),
        patch("app.llm.cds.is_safe_public_url", return_value=True),
        patch(
            "app.llm.cds._read",
            side_effect=lambda u, _s: (
                ("Common Data Set 2025-2026 Yale University", [], "playwright_pdf")
                if "2025-26" in u
                else ("Common Data Set 2024-2025 Yale University", [], "playwright_pdf")
            ),
        ),
    ):
        found = _search("Yale University 2024-25", settings)
    assert found is not None
    assert found["year"] == "2025-26"
    assert found["url"] == new_url

    s_id = _uid()
    create_auth_user(db_conn, s_id, "cds_rem@example.com")
    headers = {"Authorization": f"Bearer {make_jwt(s_id, 'cds_rem@example.com')}"}
    assert client.post("/api/auth/bootstrap", json={"role": "student", "name": "Dev", "is_minor": False}, headers=headers).status_code == 200
    with (
        patch("app.llm.cds.tavily_search", return_value=[{"url": new_url}]),
        patch("app.llm.cds.is_safe_public_url", return_value=True),
        patch("app.llm.cds._read", return_value=("Common Data Set 2025-2026 Yale University", [], "playwright_pdf")),
        patch("app.llm.cds.call_gemini_json", return_value={}),
        patch("app.llm.cds._fetch_admissions_test_policy", return_value=(None, None)),
        patch("app.llm.cds._fetch_admissions_early_deadline", return_value=("November 1", "https://admissions.yale.edu/dates")),
    ):
        res = client.post(f"/api/students/{s_id}/cds", json={"college": "Yale University 2024-25"}, headers=headers)
    assert res.status_code == 200
    assert res.json()["college_key"] == "yale-university"
    assert res.json()["college_name"] == "Yale University"
    assert res.json()["data"]["early"] == "November 1"

    del_res = client.delete(f"/api/students/{s_id}/cds/yale-university", headers=headers)
    assert del_res.status_code == 200
    assert del_res.json()["removed"] is True
    assert client.get(f"/api/students/{s_id}/cds", headers=headers).json() == []
    # pb_cds cache row remains intact after student link removal
    assert db_conn.execute("SELECT count(*) AS cnt FROM pb_cds WHERE college_key='yale-university'").fetchone()["cnt"] == 1


def test_cds_playwright_fallback_newer_unreadable_and_manual_upload(db_conn, client: TestClient):
    from app.llm.cds import _read, get_cds

    settings = get_settings().model_copy(update={"firecrawl_api_key": ""})

    # 1. Playwright fallback when _download returns None
    with (
        patch("app.llm.cds._download", return_value=None),
        patch("app.llm.cds._playwright_fetch", return_value=(b"%PDF-1.4 fake", "")),
        patch("app.llm.cds._parse_pdf_bytes", return_value=("Common Data Set 2025-2026", [])),
    ):
        txt, _rows, method = _read("https://oir.yale.edu/cds.pdf", settings)
    assert method == "playwright_pdf"
    assert "Common Data Set" in txt

    # 2. Newer unreadable CDS surfaces warning and is not cached for 30 days
    old_url = "https://oir.yale.edu/cds_2025-26.pdf"
    new_url = "https://oir.yale.edu/cds_2026-27.pdf"
    with (
        patch("app.llm.cds.tavily_search", return_value=[{"url": new_url}, {"url": old_url}]),
        patch("app.llm.cds.is_safe_public_url", return_value=True),
        patch("app.llm.cds._download", return_value=None),
        patch("app.llm.cds._playwright_fetch_html", return_value=None),
        patch(
            "app.llm.cds._read",
            side_effect=[
                ("", [], ""),  # 2026-27 unreadable
                ("Common Data Set 2025-2026 Yale University", [], "playwright_pdf"),
            ],
        ),
        patch("app.llm.cds.call_gemini_json", return_value={}),
        patch("app.llm.cds._fetch_admissions_test_policy", return_value=(None, None)),
        patch("app.llm.cds._fetch_admissions_early_deadline", return_value=(None, None)),
    ):
        row = get_cds("Yale University", settings)
    assert row["year_label"] == "2025-26"
    assert row["data"]["newer_unreadable_year"] == "2026-27"
    assert row["data"]["newer_unreadable_url"] == new_url

    # 3. Manual PDF upload: student gets 403, counsellor succeeds
    s_id, c_id = _uid(), _uid()
    create_auth_user(db_conn, s_id, "cds_up_s@example.com")
    create_auth_user(db_conn, c_id, "cds_up_c@example.com")
    hs = {"Authorization": f"Bearer {make_jwt(s_id, 'cds_up_s@example.com')}"}
    hc = {"Authorization": f"Bearer {make_jwt(c_id, 'cds_up_c@example.com')}"}
    assert client.post("/api/auth/bootstrap", json={"role": "student", "name": "S", "is_minor": False}, headers=hs).status_code == 200
    assert client.post("/api/auth/bootstrap", json={"role": "counsellor", "name": "C", "is_minor": False}, headers=hc).status_code == 200
    with db_conn.transaction():
        db_conn.execute("UPDATE pb_users SET counsellor_status = 'approved' WHERE id = %s", (c_id,))
        db_conn.execute("INSERT INTO pb_counsellor_students (counsellor_id, student_id) VALUES (%s, %s)", (c_id, s_id))

    r_stud = client.post(
        f"/api/students/{s_id}/cds/upload",
        data={"college": "Yale University"},
        files={"file": ("cds.pdf", b"%PDF-1.4 dummy", "application/pdf")},
        headers=hs,
    )
    assert r_stud.status_code == 403

    with (
        patch("app.llm.cds._parse_pdf_bytes", return_value=("Common Data Set 2025-2026\nC1. Total applied: 50,000.", [])),
        patch("app.llm.cds.call_gemini_json", return_value={}),
    ):
        r_couns = client.post(
            f"/api/students/{s_id}/cds/upload",
            data={"college": "Yale University"},
            files={"file": ("cds.pdf", b"%PDF-1.4 dummy", "application/pdf")},
            headers=hc,
        )
    assert r_couns.status_code == 200
    assert r_couns.json()["year_label"] == "2025-26"
    assert r_couns.json()["data"]["fetch_method"] == "manual_upload"
    assert r_couns.json()["data"]["applicants"] == "50,000"


def test_cds_blocks_doc_sharing_links_and_retries_known_official_url():
    from app.llm.cds import _is_doc_sharing_url

    assert _is_doc_sharing_url("https://www.scribd.com/document/123/yale-cds") is True
    assert _is_doc_sharing_url("https://oir.yale.edu/sites/default/files/yale_cds_2025-26_md_20260616.pdf") is False

    settings = get_settings().model_copy(update={"firecrawl_api_key": ""})
    known_url = "https://oir.yale.edu/sites/default/files/yale_cds_2025-26_md_20260616.pdf"
    scribd_url = "https://www.scribd.com/document/1074387804/yale-cds-2026-27"
    with (
        patch("app.llm.cds.tavily_search", return_value=[{"url": scribd_url}]),
        patch("app.llm.cds.is_safe_public_url", return_value=True),
        patch("app.llm.cds._read", return_value=("Common Data Set 2025-2026 Yale University", [], "playwright_pdf")),
    ):
        found = _search("Yale University", settings, known_urls=[known_url])
    assert found is not None
    assert found["url"] == known_url
    assert found["year"] == "2025-26"


def test_cds_verified_library_first_news_filter_staleness_and_admin_api(db_conn, client: TestClient):
    from app.llm.cds import _extract_year_from_document, _is_news_or_announcement, _is_too_old_year, get_cds

    # 1. Document-only year & current/future academic year filter
    assert _extract_year_from_document("Common Data Set 2015-2016\nC1. Total applied: 10,000") == "2015-16"
    assert _is_too_old_year("2015-16") is True
    assert _is_too_old_year("2024-25") is True
    assert _is_too_old_year("2025-26") is False
    assert _is_too_old_year("2026-27") is False

    # 2. News & announcement pages rejected
    assert _is_news_or_announcement(
        "http://www.irp.gatech.edu/irp-news/2025-2026-common-data-set-now-available",
        "The 2025-2026 Common Data Set is now available on our site.",
    ) is True

    # 3. Admin upload -> edit -> mark verified, and student/get_cds serves verified library first
    a_id, s_id = _uid(), _uid()
    create_auth_user(db_conn, a_id, "cds_adm@example.com")
    create_auth_user(db_conn, s_id, "cds_st@example.com")
    ha = {"Authorization": f"Bearer {make_jwt(a_id, 'cds_adm@example.com')}"}
    hs = {"Authorization": f"Bearer {make_jwt(s_id, 'cds_st@example.com')}"}
    assert client.post("/api/auth/bootstrap", json={"role": "student", "name": "Admin", "is_minor": False}, headers=ha).status_code == 200
    assert client.post("/api/auth/bootstrap", json={"role": "student", "name": "Stu", "is_minor": False}, headers=hs).status_code == 200
    with db_conn.transaction():
        db_conn.execute("UPDATE pb_users SET role = 'admin' WHERE id = %s", (a_id,))

    # Non-admin gets 403
    assert client.get("/api/admin/cds", headers=hs).status_code == 403

    with (
        patch("app.llm.cds._parse_pdf_bytes", return_value=("Common Data Set 2025-2026\nC1. Total applied: 40,000.", [])),
        patch("app.llm.cds.call_gemini_json", return_value={}),
    ):
        up = client.post(
            "/api/admin/cds/upload",
            data={"college": "Georgia Tech"},
            files={"file": ("gt_cds.pdf", b"%PDF-1.4 dummy", "application/pdf")},
            headers=ha,
        )
    assert up.status_code == 200
    assert up.json()["is_verified"] is False
    assert up.json()["year_label"] == "2025-26"

    patch_res = client.patch(
        "/api/admin/cds/georgia-tech",
        json={"is_verified": True, "data": {**up.json()["data"], "app_fee": "$75"}},
        headers=ha,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["is_verified"] is True
    assert patch_res.json()["data"]["app_fee"] == "$75"

    # Verified library first: get_cds returns verified row without calling live search
    settings = get_settings()
    with patch("app.llm.cds._search") as mock_search:
        row = get_cds("Georgia Tech", settings)
        mock_search.assert_not_called()
    assert row["is_verified"] is True
    assert row["data"]["app_fee"] == "$75"
