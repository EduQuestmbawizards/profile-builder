# Report v2 ("Ultimate Guide to Profile Building") Architecture

## Overview
Report v2 (`schema_version: 2`) reproduces the 26-section structure and depth of the EduQuest mentorship manual while personalizing every section from the student's anonymized profile (`sanitizer.py`).

## Content Classes
- **S (Static framework):** Stored in `pb_content_blocks` (admin-editable via `/admin/content`, versioned, seeded by `app/seed_v2.py`).
- **P (Personalised ideation):** Generated in parallel by `app/llm/v2_ideation.py`. Validated by `validate_p_class_payload` to forbid URLs, calendar dates, monetary fees, and student names.
- **V (Verified opportunities):** Researched and verified by `app/llm/dossier_researcher.py` (`RESEARCH_APPROACH=tavily|grounded`) + `app/llm/memory_cache.py` + `app/llm/deadlines.py`. Unverifiable dates/fees become `"Not found, check official page"`. Empty sections fall back to `pb_curated_resources` (still verified live before display).
- **T (Timeline / planner):** Python builds the grade- and country-aware skeleton in `app/llm/timeline_builder.py`; LLM polishes wording only.

## 26-Section Order
1. `cover` (S)
2. `eduquest_intro` (S)
3. `field_overview_and_analysis` (P)
4. `focus_a` (P)
5. `focus_b` (P)
6. `focus_c` (P)
7. `grade_12_process` (S)
8. `academic_roadmap_timeline` (T)
9. `academic_strengths_narrative` (P)
10. `extracurriculars_leadership` (P + togglable S NGO note)
11. `internships_explainer` (S)
12. `internships_table` (V + Additional Notes)
13. `community_self_driven` (S)
14. `project_ideas` (P)
15. `publicize_tips` (S)
16. `research_topics` (P + V)
17. `article_ideas` (P + V)
18. `how_to_research` (S + V + P)
19. `portfolio_links` (V)
20. `beginner_courses` (V)
21. `summer_programs` (V, sorted by upcoming deadline, closed hidden unless expected)
22. `passion_projects` (P)
23. `competitions` (V, sorted by upcoming deadline)
24. `recommended_online_programs` (V)
25. `colleges_and_scholarships` (V)
26. `closing` (S)

## How to Add a New Section
1. Append `(section_id, title, section_class)` to `SECTION_ORDER` in `backend/app/report_v2_schema.py`.
2. Populate its payload in `build_report_v2` (`backend/app/llm/report_v2_builder.py`).
3. Add rendering rules if needed in `frontend/src/components/report-v2/report-v2-viewer.tsx` and `backend/app/pdf_export.py`.

## How to Edit Static Content & Curated Resources
- Sign in as an `admin` and open `/admin/content` (backed by `/api/admin/content-blocks` and `/api/admin/curated-resources`).
- Saving a content block creates a new version in `pb_content_blocks`.
