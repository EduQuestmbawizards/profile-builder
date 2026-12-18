from __future__ import annotations

from typing import Any

import psycopg

CONTENT_BLOCKS_SEED: list[dict[str, Any]] = [
    {
        "key": "cover",
        "title": "The Ultimate Guide to Profile Building",
        "body": "Personalized 1-to-1 Profile Building & College Consulting",
        "metadata": {
            "footer": "EduQuest: Reimagining Education",
            "tagline": "Your personalized roadmap for academics, extracurriculars, and admissions",
        },
    },
    {
        "key": "eduquest_intro",
        "title": "EduQuest Mentorship: 1-to-1 Profile Building and College Consulting",
        "body": (
            "EduQuest's consulting services help you plan and apply to leading universities globally and in India. "
            "Our experienced mentors guide you in selecting right-fit programs, strengthening your academic and "
            "extracurricular narrative, and preparing strong applications.\n\n"
            "Our aim is to empower you to make informed decisions in your pursuit of higher education through "
            "a methodical, ethical, and collaborative 360° approach that maximizes your potential."
        ),
        "metadata": {
            "triangle": {
                "center": "Proven 360° Approach",
                "top": {
                    "label": "EXTRACURRICULARS",
                    "points": [
                        "Improving Current Activities",
                        "Creating New Opportunities",
                        "Building Strong Connections",
                    ],
                },
                "bottom_left": {
                    "label": "COLLEGE",
                    "points": [
                        "Roadmap and Test Prep",
                        "Aiming College",
                        "Exploring Careers",
                    ],
                },
                "bottom_right": {
                    "label": "ACADEMIC PROFILE",
                    "points": [
                        "Choosing Strategically",
                        "AP / Board Subjects & Schedule",
                        "Other Academic Growth",
                    ],
                },
            }
        },
    },
    {
        "key": "focus_a_headings",
        "title": "FOCUS A: HONING YOUR PROFILE",
        "body": "Three pillars to sharpen your current direction and build distinctive depth.",
        "metadata": {
            "a1_heading": "1. An Early Preview of the College Application Process",
            "a2_heading": "2. Solidifying Your Current Extracurriculars",
            "a3_heading": "3. Creating New Verticals",
        },
    },
    {
        "key": "focus_b_headings",
        "title": "FOCUS B: LAYING AN ACADEMIC ROADMAP FOR COLLEGE APPLICATIONS",
        "body": "Standardized testing, advanced coursework, and portfolio documentation.",
        "metadata": {
            "b1_heading": "1. SAT/ACT Preparation Primer",
            "b2_heading": "2. Advanced Placement (AP) & Board-Equivalent Rigor",
            "b3_heading": "3. Building an Extracurricular Binder",
        },
    },
    {
        "key": "focus_c_headings",
        "title": "FOCUS C: ACADEMIC BUILD-UP",
        "body": "Core grades, external academic growth, and high-school transition strategy.",
        "metadata": {
            "c1_heading": "1. Focusing Grades",
            "c2_heading": "2. External Academic Growth",
            "c3_heading": "3. High School Transition",
        },
    },
    {
        "key": "grade_12_process",
        "title": "Grade 12: Complete Application Process",
        "body": (
            "Months of comprehensive, structured support for your university applications:\n"
            "- Assist in selecting the best-fit universities across dream, target, and safe tiers.\n"
            "- Review and guide your personal statements, supplemental essays, and activity lists.\n"
            "- Map out letters of recommendation (LORs), predicted scores, and honors lists.\n"
            "- Polish your resume, academic portfolio, and interview readiness.\n"
            "- Keep every submission milestone on schedule across early and regular cycles."
        ),
        "metadata": {
            "early_grade_note": "What Is Coming in Grade 12 (Early Preview for Grades 9–10)"
        },
    },
    {
        "key": "ngo_certificate_note",
        "title": "Community Impact & Volunteering",
        "body": "NGO certificate, 100 hours, provided by EduQuest upon verified completion of community service.",
        "metadata": {"hours": 100, "provider": "EduQuest"},
    },
    {
        "key": "internships_explainer",
        "title": "Internships / Job Shadowing",
        "body": (
            "- Gain practical exposure by participating in structured job shadowing or internships.\n"
            "- Job shadowing lets you observe professionals in your target field and learn daily workflows.\n"
            "- Internships give you hands-on project experience and measurable outcomes.\n"
            "- Both demonstrate initiative, career clarity, and real-world readiness on college applications."
        ),
        "metadata": {},
    },
    {
        "key": "community_self_driven",
        "title": "Community Teaching & Self-Driven Projects",
        "body": (
            "Share your knowledge with peers, younger students, or community members to demonstrate communication "
            "and leadership.\n\n"
            "Self-Driven Projects showcase intrinsic motivation and initiative:\n"
            "- Build a dedicated website or interactive toolkit.\n"
            "- Host a structured workshop or mini online course.\n"
            "- Pursue a long-term passion project with measurable reach.\n"
            "- Self-publish a guide/book, launch a podcast or YouTube series, run an awareness campaign, "
            "document an invention/patent, or maintain a focused analytical blog."
        ),
        "metadata": {
            "formats": [
                "Website",
                "Workshop or Online Course",
                "Passion Project",
                "Self-Published Guide",
                "Podcast",
                "YouTube Channel",
                "Informational Campaign",
                "Patent / Prototype",
                "Analytical Blog",
            ]
        },
    },
    {
        "key": "publicize_tips",
        "title": "Tips to Publicize Your Projects",
        "body": (
            "- Build a clean portfolio site using Notion, GitHub Pages, or WordPress to showcase all projects.\n"
            "- Share insights consistently on LinkedIn, Medium, or Substack.\n"
            "- Submit formal papers or essays to verified high school research journals.\n"
            "- Repurpose project findings into short explainer videos, infographics, or community workshops.\n"
            "- Present your work at verified competitions, symposiums, and student conferences."
        ),
        "metadata": {},
    },
    {
        "key": "research_articles_intro",
        "title": "Research and Articles",
        "body": (
            "Engaging in independent research and publishing analytical articles demonstrates intellectual curiosity, "
            "structured thinking, and mastery of your intended field. Gather credible sources, analyze data or "
            "case studies, and communicate your findings clearly."
        ),
        "metadata": {},
    },
    {
        "key": "how_to_research",
        "title": "How to Conduct Research and Write Articles",
        "body": (
            "1. Literature Review: Use academic databases such as Google Scholar, JSTOR, and university repositories "
            "to survey existing papers and identify open questions.\n"
            "2. Experimental / Data Research: Design a clear methodology, collect public or experimental data "
            "systematically, and analyze results objectively.\n"
            "3. Article Structure: Outline -> Introduction (context & thesis) -> Body (findings & analysis) -> "
            "Conclusion (implications & future scope) -> References (accurate citations, zero plagiarism).\n"
            "4. Tips for Submission: Read each journal's submission guidelines carefully, proofread thoroughly, "
            "submit original unpublished work, respect deadlines, and seek mentor feedback before submitting."
        ),
        "metadata": {},
    },
    {
        "key": "closing",
        "title": "Closing & Verification Note",
        "body": (
            "Thanks,\nEduQuest Team\n\n"
            "Important: Always confirm final deadlines, fees, and eligibility directly on each program's official page "
            "before applying."
        ),
        "metadata": {"footer": "EduQuest: Reimagining Education"},
    },
]

CURATED_RESOURCES_SEED: list[dict[str, Any]] = [
    # Journals and publication platforms
    {"section_kind": "journals_and_platforms", "name": "The Concord Review", "url": "https://www.tcr.org", "provider_or_organizer": "The Concord Review", "field_tags": ["economics", "history", "law", "policy", "humanities", "business"], "grade_bands": ["9-12"], "country_tags": ["International", "India", "USA"]},
    {"section_kind": "journals_and_platforms", "name": "Journal of Student Research", "url": "https://www.jsr.org", "provider_or_organizer": "JSR", "field_tags": ["stem", "economics", "finance", "cs", "ai", "medicine", "engineering", "management"], "grade_bands": ["9-12"], "country_tags": ["International", "India", "USA"]},
    {"section_kind": "journals_and_platforms", "name": "Curieux Academic Journal", "url": "https://www.curieuxacademicjournal.com", "provider_or_organizer": "Curieux", "field_tags": ["all", "economics", "stem", "cs", "medicine", "law", "arts"], "grade_bands": ["9-12"], "country_tags": ["International", "India"]},
    {"section_kind": "journals_and_platforms", "name": "The Young Researcher", "url": "https://www.theyoungresearcher.com", "provider_or_organizer": "The Young Researcher", "field_tags": ["economics", "social_sciences", "policy", "law", "business"], "grade_bands": ["9-12"], "country_tags": ["International", "India"]},
    {"section_kind": "journals_and_platforms", "name": "Polyphony Lit", "url": "https://www.polyphonylit.org", "provider_or_organizer": "Polyphony Lit", "field_tags": ["arts", "film", "literature", "humanities", "debate"], "grade_bands": ["9-12"], "country_tags": ["International", "India"]},
    {"section_kind": "journals_and_platforms", "name": "STEM Fellowship Journal", "url": "https://stemfellowship.org", "provider_or_organizer": "STEM Fellowship", "field_tags": ["stem", "cs", "ai", "data_science", "engineering", "medicine", "actuarial"], "grade_bands": ["9-12"], "country_tags": ["International", "India"]},
    {"section_kind": "journals_and_platforms", "name": "The Teen Magazine", "url": "https://www.theteenmagazine.com", "provider_or_organizer": "The Teen Magazine", "field_tags": ["leadership", "business", "arts", "film", "debate", "social_impact"], "grade_bands": ["9-12"], "country_tags": ["International", "India"]},
    {"section_kind": "journals_and_platforms", "name": "Incognito Press", "url": "https://www.incognitopress.org", "provider_or_organizer": "Incognito Press", "field_tags": ["law", "policy", "ethics", "debate", "humanities"], "grade_bands": ["9-12"], "country_tags": ["International", "India"]},

    # Online courses (Coursera / edX beginner courses)
    {"section_kind": "online_courses", "name": "Financial Markets", "url": "https://www.coursera.org/learn/financial-markets-global", "provider_or_organizer": "Yale University (Coursera)", "field_tags": ["economics", "finance", "business", "management", "actuarial"], "grade_bands": ["9-12"], "country_tags": ["International", "India"]},
    {"section_kind": "online_courses", "name": "Essentials of Entrepreneurship", "url": "https://www.coursera.org/learn/entrepreneurship-development", "provider_or_organizer": "UC Irvine (Coursera)", "field_tags": ["entrepreneurship", "business", "management"], "grade_bands": ["9-12"], "country_tags": ["International", "India"]},
    {"section_kind": "online_courses", "name": "Introduction to Public Speaking", "url": "https://www.coursera.org/learn/public-speaking", "provider_or_organizer": "University of Washington (Coursera)", "field_tags": ["debate", "law", "leadership", "management", "arts"], "grade_bands": ["9-12"], "country_tags": ["International", "India"]},
    {"section_kind": "online_courses", "name": "CS50x: Introduction to Computer Science", "url": "https://cs50.harvard.edu/x/", "provider_or_organizer": "Harvard University (edX)", "field_tags": ["cs", "ai", "engineering", "data_science"], "grade_bands": ["9-12"], "country_tags": ["International", "India"]},
    {"section_kind": "online_courses", "name": "Machine Learning Specialization", "url": "https://www.coursera.org/specializations/machine-learning-introduction", "provider_or_organizer": "Stanford & DeepLearning.AI", "field_tags": ["cs", "ai", "data_science", "engineering"], "grade_bands": ["10-12"], "country_tags": ["International", "India"]},
    {"section_kind": "online_courses", "name": "Introduction to Psychology", "url": "https://www.coursera.org/learn/introduction-psychology", "provider_or_organizer": "Yale University (Coursera)", "field_tags": ["medicine", "psychology", "behavioral_economics", "law"], "grade_bands": ["9-12"], "country_tags": ["International", "India"]},

    # Recommended online programs for high schoolers
    {"section_kind": "recommended_online_programs", "name": "LSE Online Certificate Courses", "url": "https://www.lse.ac.uk/study-at-lse/online-learning", "provider_or_organizer": "London School of Economics", "field_tags": ["economics", "finance", "policy", "law", "management"], "grade_bands": ["11-12"], "country_tags": ["International", "UK", "India"]},
    {"section_kind": "recommended_online_programs", "name": "Northeastern Pre-CollegEDGE Online Programs", "url": "https://precollege.northeastern.edu/", "provider_or_organizer": "Northeastern University", "field_tags": ["business", "law", "cs", "engineering", "leadership"], "grade_bands": ["9-12"], "country_tags": ["International", "USA", "India"]},

    # Summer programs
    {"section_kind": "summer_programs", "name": "NYU Precollege", "url": "https://www.nyu.edu/admissions/high-school-and-middle-school-programs/high-school-programs/nyu-precollege.html", "provider_or_organizer": "New York University", "field_tags": ["economics", "business", "cs", "arts", "film", "law"], "grade_bands": ["10-12"], "country_tags": ["International", "USA", "India"]},
    {"section_kind": "summer_programs", "name": "Columbia Pre-College Programs", "url": "https://precollege.sps.columbia.edu/", "provider_or_organizer": "Columbia University", "field_tags": ["economics", "finance", "cs", "medicine", "law", "arts"], "grade_bands": ["9-12"], "country_tags": ["International", "USA", "India"]},
    {"section_kind": "summer_programs", "name": "Yale Summer Session", "url": "https://summer.yale.edu/", "provider_or_organizer": "Yale University", "field_tags": ["economics", "policy", "stem", "humanities", "arts"], "grade_bands": ["11-12"], "country_tags": ["International", "USA", "India"]},
    {"section_kind": "summer_programs", "name": "Wharton Global Youth Program", "url": "https://globalyouth.wharton.upenn.edu/", "provider_or_organizer": "University of Pennsylvania", "field_tags": ["business", "finance", "management", "entrepreneurship", "economics"], "grade_bands": ["9-12"], "country_tags": ["International", "USA", "India"]},
    {"section_kind": "summer_programs", "name": "Stanford Pre-Collegiate Summer Institutes", "url": "https://summerinstitutes.spcs.stanford.edu/", "provider_or_organizer": "Stanford University", "field_tags": ["cs", "ai", "engineering", "medicine", "economics", "arts"], "grade_bands": ["9-11"], "country_tags": ["International", "USA", "India"]},

    # Competitions
    {"section_kind": "competitions", "name": "Diamond Challenge", "url": "https://diamondchallenge.org/", "provider_or_organizer": "University of Delaware", "field_tags": ["entrepreneurship", "business", "management"], "grade_bands": ["9-12"], "country_tags": ["International", "India", "USA"]},
    {"section_kind": "competitions", "name": "Blue Ocean Student Entrepreneur Competition", "url": "https://blueoceancompetition.org/", "provider_or_organizer": "Blue Ocean", "field_tags": ["entrepreneurship", "business", "management", "innovation"], "grade_bands": ["9-12"], "country_tags": ["International", "India"]},
    {"section_kind": "competitions", "name": "International Economics Olympiad (IEO)", "url": "https://ecolymp.org/", "provider_or_organizer": "IEO", "field_tags": ["economics", "finance", "business"], "grade_bands": ["9-12"], "country_tags": ["International", "India"]},
    {"section_kind": "competitions", "name": "Wharton Global High School Investment Competition", "url": "https://globalyouth.wharton.upenn.edu/investment-competition/", "provider_or_organizer": "Wharton Global Youth", "field_tags": ["finance", "economics", "business", "management"], "grade_bands": ["9-12"], "country_tags": ["International", "India"]},
    {"section_kind": "competitions", "name": "Regeneron ISEF", "url": "https://www.societyforscience.org/isef/", "provider_or_organizer": "Society for Science", "field_tags": ["stem", "cs", "ai", "engineering", "medicine"], "grade_bands": ["9-12"], "country_tags": ["International", "India", "USA"]},
    {"section_kind": "competitions", "name": "John Locke Essay Competition", "url": "https://www.johnlockeinstitute.com/essay-competition", "provider_or_organizer": "John Locke Institute", "field_tags": ["law", "policy", "economics", "debate", "humanities"], "grade_bands": ["9-12"], "country_tags": ["International", "UK", "India"]},

    # Internships
    {"section_kind": "internships", "name": "Ladder Internships", "url": "https://www.ladderinternships.com/", "provider_or_organizer": "Ladder Internships", "field_tags": ["business", "management", "cs", "ai", "medicine", "economics"], "grade_bands": ["9-12"], "country_tags": ["International", "India", "USA"]},
    {"section_kind": "internships", "name": "Polygence Research Program", "url": "https://www.polygence.org/", "provider_or_organizer": "Polygence", "field_tags": ["all", "economics", "cs", "ai", "medicine", "law", "arts"], "grade_bands": ["9-12"], "country_tags": ["International", "India", "USA"]},
    {"section_kind": "internships", "name": "StandOut Connect", "url": "https://www.standoutconnect.org/", "provider_or_organizer": "StandOut Connect", "field_tags": ["business", "entrepreneurship", "management", "cs", "marketing"], "grade_bands": ["9-12"], "country_tags": ["International", "India", "USA"]},

    # Portfolio resources
    {"section_kind": "portfolio_resources", "name": "LinkedIn for High School Students", "url": "https://www.linkedin.com/", "provider_or_organizer": "LinkedIn", "field_tags": ["all", "business", "management", "economics", "law", "cs"], "grade_bands": ["9-12"], "country_tags": ["International", "India"]},
    {"section_kind": "portfolio_resources", "name": "GitHub Student Developer Pack", "url": "https://education.github.com/pack", "provider_or_organizer": "GitHub", "field_tags": ["cs", "ai", "engineering", "data_science"], "grade_bands": ["9-12"], "country_tags": ["International", "India"]},
    {"section_kind": "portfolio_resources", "name": "Behance Creative Portfolios", "url": "https://www.behance.net/", "provider_or_organizer": "Adobe Behance", "field_tags": ["arts", "film", "design", "architecture"], "grade_bands": ["9-12"], "country_tags": ["International", "India"]},
    {"section_kind": "portfolio_resources", "name": "SlideRoom Portfolio Submission Guide", "url": "https://www.slideroom.com/", "provider_or_organizer": "Liaison SlideRoom", "field_tags": ["arts", "film", "design", "architecture"], "grade_bands": ["11-12"], "country_tags": ["International", "USA"]},
    {"section_kind": "portfolio_resources", "name": "MoMath Math Gym", "url": "https://momath.org/math-gym/", "provider_or_organizer": "National Museum of Mathematics", "field_tags": ["math", "stem", "actuarial", "engineering", "cs"], "grade_bands": ["9-12"], "country_tags": ["International", "India", "USA"]},

    # Colleges
    {"section_kind": "colleges_and_scholarships", "name": "London School of Economics Undergraduate Admissions", "url": "https://www.lse.ac.uk/study-at-lse/Undergraduate", "provider_or_organizer": "LSE", "field_tags": ["economics", "finance", "management", "law", "policy"], "grade_bands": ["11-12"], "country_tags": ["UK", "International"]},
    {"section_kind": "colleges_and_scholarships", "name": "New York University Undergraduate Admissions", "url": "https://www.nyu.edu/admissions/undergraduate-admissions.html", "provider_or_organizer": "NYU", "field_tags": ["business", "economics", "film", "arts", "cs"], "grade_bands": ["11-12"], "country_tags": ["USA", "International"]},
    {"section_kind": "colleges_and_scholarships", "name": "Ashoka University Undergraduate Admissions", "url": "https://www.ashoka.edu.in/admissions/", "provider_or_organizer": "Ashoka University", "field_tags": ["economics", "management", "cs", "law", "humanities"], "grade_bands": ["11-12"], "country_tags": ["India"]},
    {"section_kind": "colleges_and_scholarships", "name": "National University of Singapore Undergraduate Admissions", "url": "https://www.nus.edu.sg/oam", "provider_or_organizer": "NUS", "field_tags": ["cs", "ai", "engineering", "business", "economics", "medicine"], "grade_bands": ["11-12"], "country_tags": ["Singapore", "International"]},
]


def ensure_v2_seeds(conn: psycopg.Connection[Any]) -> None:
    """Idempotently seed pb_content_blocks and pb_curated_resources."""
    with conn.transaction():
        with conn.cursor() as cur:
            for blk in CONTENT_BLOCKS_SEED:
                cur.execute(
                    """
                    INSERT INTO pb_content_blocks (key, version, locale, title, body, metadata, editable_by_admin, is_active)
                    VALUES (%s, 1, 'en', %s, %s, %s::jsonb, true, true)
                    ON CONFLICT (key, version, locale) DO NOTHING
                    """,
                    (
                        blk["key"],
                        blk["title"],
                        blk["body"],
                        psycopg.types.json.Jsonb(blk.get("metadata") or {}),
                    ),
                )
            for res in CURATED_RESOURCES_SEED:
                cur.execute(
                    """
                    INSERT INTO pb_curated_resources (
                        section_kind, name, url, provider_or_organizer,
                        field_tags, grade_bands, country_tags, notes, is_active
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, true)
                    ON CONFLICT (section_kind, lower(name)) DO NOTHING
                    """,
                    (
                        res["section_kind"],
                        res["name"],
                        res["url"],
                        res["provider_or_organizer"],
                        res["field_tags"],
                        res["grade_bands"],
                        res["country_tags"],
                        res.get("notes", ""),
                    ),
                )


if __name__ == "__main__":
    from app.db import get_pool

    with get_pool().connection() as c:
        ensure_v2_seeds(c)
    print("Seeded pb_content_blocks and pb_curated_resources successfully.")
