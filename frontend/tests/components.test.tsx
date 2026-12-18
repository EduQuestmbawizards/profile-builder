import assert from "node:assert/strict";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

import { DeadlineBadge, SourceLink, VerifiedBadge } from "../src/components/report-v2/badges";
import { TriangleApproach } from "../src/components/report-v2/triangle-approach";
import { TimelineView } from "../src/components/report-v2/timeline-view";
import { AskAIDrawer } from "../src/components/report-v2/ask-ai-drawer";
import { ReportV2Viewer } from "../src/components/report-v2/report-v2-viewer";
import type { StudentReportData } from "../src/lib/api";

test("DeadlineBadge, VerifiedBadge, and SourceLink render safely", () => {
  const closingHtml = renderToStaticMarkup(React.createElement(DeadlineBadge, { badge: "Closing soon", daysLeft: 12 }));
  assert.match(closingHtml, /Closing soon/);
  assert.match(closingHtml, /\(12d\)/);

  const verHtml = renderToStaticMarkup(React.createElement(VerifiedBadge, { verifiedOn: "2026-12-18" }));
  assert.match(verHtml, /Verified 2026-12-18/);

  const goodLink = renderToStaticMarkup(React.createElement(SourceLink, { url: "https://example.edu/apply" }));
  assert.match(goodLink, /href="https:\/\/example\.edu\/apply"/);
  assert.match(goodLink, /rel="noopener noreferrer"/);

  const badLink = renderToStaticMarkup(React.createElement(SourceLink, { url: "javascript:alert(1)" }));
  assert.doesNotMatch(badLink, /javascript:/);
  assert.match(badLink, /Not found, check official page/);
});

test("TriangleApproach and TimelineView render EduQuest structure", () => {
  const triHtml = renderToStaticMarkup(React.createElement(TriangleApproach, {}));
  assert.match(triHtml, /360° Approach/);
  assert.match(triHtml, /EXTRACURRICULARS/);

  const tlHtml = renderToStaticMarkup(
    React.createElement(TimelineView, {
      stageLabel: "11th Standard",
      intakeYear: 2028,
      milestones: [{ period: "June – July", focus: "Launch flagship project", timing: "typical" }],
      tips: ["Confirm deadlines on official sites"],
    })
  );
  assert.match(tlHtml, /11th Standard Timeline/);
  assert.match(tlHtml, /June – July/);
  assert.match(tlHtml, /typical/);
});

test("AskAIDrawer renders scoped chip and quick-reply buttons", () => {
  const drawerHtml = renderToStaticMarkup(
    React.createElement(AskAIDrawer, {
      open: true,
      onClose: () => {},
      scope: { section_id: "summer_programs", section_title: "Summer Programs", item_id: "NYU", point_title: "NYU Precollege" },
      accessToken: "tok",
      studentId: "stu-1",
      reportId: "rep-1",
    })
  );
  assert.match(drawerHtml, /Summer Programs &gt; NYU Precollege/);
  assert.match(drawerHtml, /Explain in simple words/);
  assert.match(drawerHtml, /Add to roadmap/);
});

test("ReportV2Viewer renders sections, empty state, and counsellor quality badge", () => {
  const report: StudentReportData = {
    id: "rep-1",
    student_id: "stu-1",
    status: "draft",
    requires_review: true,
    version: 2,
    created_at: "2026-12-18T00:00:00Z",
    sections: {
      schema_version: 2,
      sections_order: ["cover", "summer_programs", "project_ideas"],
      sections_v2: {
        cover: {
          section_id: "cover",
          title: "Cover",
          section_class: "S",
          status: "completed",
          payload: { title: "The Ultimate Guide to Profile Building", student_first_name: "Ananya", grade: "11", intended_field: "Economics", date: "2026-12-18" },
        },
        summer_programs: {
          section_id: "summer_programs",
          title: "Pre-College Summer Programs",
          section_class: "V",
          status: "completed",
          payload: { items: [], empty_reason: "No open summer programs verified yet." },
        },
        project_ideas: {
          section_id: "project_ideas",
          title: "High-Impact Project Ideas",
          section_class: "P",
          status: "completed",
          quality_score: { overall: 62, passed: false },
          payload: {
            rows: [{ project_title: "EcoFootball", description: "Sports economics study", why_you: "Unites football and economics" }],
          },
        },
      },
    },
  };

  const html = renderToStaticMarkup(
    React.createElement(ReportV2Viewer, {
      report,
      accessToken: "tok",
      studentId: "stu-1",
      isCounsellor: true,
      onRegenerateSection: () => {},
    })
  );
  assert.match(html, /The Ultimate Guide to Profile Building/);
  assert.match(html, /No open summer programs verified yet/);
  assert.match(html, /Try again/);
  assert.match(html, /Quality: 62\/100/);
  assert.match(html, /Low confidence/);
});
