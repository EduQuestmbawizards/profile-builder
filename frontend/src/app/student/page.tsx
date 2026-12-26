"use client";

import StudentPlannerPage from "./planner/page";

/** Default /student view now renders the 7-tab EduQuest Elite Planner.
 *  The full A4 report remains available at /student/report. */
export default function StudentHomePage() {
  return <StudentPlannerPage />;
}
