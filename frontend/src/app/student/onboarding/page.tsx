"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { createSupabaseBrowserClient } from "@/lib/supabase";
import { api, getDestinationForUser, ProfilerRunData, studentApi, UserMe } from "@/lib/api";
import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

const STEP_TITLES = [
  "Academics",
  "Hobbies",
  "Achievements",
  "Goals",
  "Countries & Budget",
  "Profiler Review",
];

export default function StudentOnboardingPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserMe | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [step, setStep] = useState(1);

  const [className, setClassName] = useState("");
  const [board, setBoard] = useState("");
  const [marksText, setMarksText] = useState("");
  const [hobbiesText, setHobbiesText] = useState("");
  const [achievementsText, setAchievementsText] = useState("");
  const [primaryGoal, setPrimaryGoal] = useState("");
  const [targetMajor, setTargetMajor] = useState("");
  const [countriesText, setCountriesText] = useState("");
  const [budget, setBudget] = useState("");
  const [favSubjectsText, setFavSubjectsText] = useState("");
  const [weakSubjectsText, setWeakSubjectsText] = useState("");
  const [apIbSubjectsText, setApIbSubjectsText] = useState("");
  const [sportsText, setSportsText] = useState("");
  const [activitiesText, setActivitiesText] = useState("");
  const [leadershipText, setLeadershipText] = useState("");
  const [testStatusText, setTestStatusText] = useState("");
  const [scholarshipNeed, setScholarshipNeed] = useState("");
  const [hoursPerWeek, setHoursPerWeek] = useState("");
  const [dateOfBirth, setDateOfBirth] = useState("");
  const [citizenship, setCitizenship] = useState("");
  const [expectedGradYear, setExpectedGradYear] = useState("");
  const [summerAvailability, setSummerAvailability] = useState("");
  const [programFormatPref, setProgramFormatPref] = useState("");

  const [profilerData, setProfilerData] = useState<ProfilerRunData | null>(null);
  const [followUpAnswers, setFollowUpAnswers] = useState<Record<string, string>>({});

  const [saving, setSaving] = useState(false);
  const [runningProfiler, setRunningProfiler] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  useEffect(() => {
    async function init() {
      try {
        const supabase = createSupabaseBrowserClient();
        const { data } = await supabase.auth.getSession();
        if (!data.session) {
          router.replace("/login");
          return;
        }
        const accessToken = data.session.access_token;
        const me = await api.me(accessToken);
        if (me.role !== "student" || me.consent_status === "pending") {
          router.replace(getDestinationForUser(me));
          return;
        }
        setUser(me);
        setToken(accessToken);

        const [prof, profiler] = await Promise.all([
          studentApi.getProfile(accessToken, me.id),
          studentApi.getProfiler(accessToken, me.id),
        ]);

        setClassName(prof.class_name || "");
        setBoard(prof.board || "");
        setMarksText(
          Object.entries(prof.marks || {})
            .map(([k, v]) => `${k}: ${v}`)
            .join("\n")
        );
        setHobbiesText((prof.hobbies || []).join(", "));
        setAchievementsText((prof.achievements || []).join("\n"));
        setPrimaryGoal(String(prof.goals?.primary_goal || ""));
        setTargetMajor(String(prof.goals?.target_major || ""));
        setDateOfBirth(prof.date_of_birth || "");
        setCitizenship(prof.citizenship || "");
        setExpectedGradYear(prof.expected_graduation_year ? String(prof.expected_graduation_year) : "");
        setSummerAvailability(prof.summer_availability || "");
        setProgramFormatPref(prof.program_format_preference || "");
        setFavSubjectsText(String(prof.goals?.favourite_subjects || ""));
        setWeakSubjectsText(String(prof.goals?.weak_subjects || ""));
        setApIbSubjectsText(String(prof.goals?.ap_ib_subjects || ""));
        setSportsText(String(prof.goals?.sports || ""));
        setActivitiesText(String(prof.goals?.current_activities || ""));
        setLeadershipText(String(prof.goals?.leadership_roles || ""));
        setTestStatusText(String(prof.goals?.test_status || ""));
        setScholarshipNeed(String(prof.goals?.scholarship_need || ""));
        setHoursPerWeek(String(prof.goals?.hours_per_week_available || ""));
        setCountriesText((prof.countries || []).join(", "));
        setBudget(prof.budget || "");
        setStep(prof.onboarding_step || 1);

        if (profiler?.profiler_output && Object.keys(profiler.profiler_output).length > 0) {
          setProfilerData(profiler);
          setFollowUpAnswers(profiler.follow_up_answers || {});
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load onboarding");
      }
    }
    init();
  }, [router]);

  function buildPayload(targetStep: number, complete: boolean) {
    const marks: Record<string, string> = {};
    for (const line of marksText.split("\n")) {
      const idx = line.indexOf(":");
      if (idx > 0) {
        const k = line.slice(0, idx).trim();
        const v = line.slice(idx + 1).trim();
        if (k && v) marks[k] = v;
      }
    }
    const hobbies = hobbiesText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const achievements = achievementsText
      .split("\n")
      .map((s) => s.trim())
      .filter(Boolean);
    const countries = countriesText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    const goals: Record<string, string> = {};
    if (primaryGoal.trim()) goals.primary_goal = primaryGoal.trim();
    if (targetMajor.trim()) goals.target_major = targetMajor.trim();
    if (favSubjectsText.trim()) goals.favourite_subjects = favSubjectsText.trim();
    if (weakSubjectsText.trim()) goals.weak_subjects = weakSubjectsText.trim();
    if (apIbSubjectsText.trim()) goals.ap_ib_subjects = apIbSubjectsText.trim();
    if (sportsText.trim()) goals.sports = sportsText.trim();
    if (activitiesText.trim()) goals.current_activities = activitiesText.trim();
    if (leadershipText.trim()) goals.leadership_roles = leadershipText.trim();
    if (testStatusText.trim()) goals.test_status = testStatusText.trim();
    if (scholarshipNeed.trim()) goals.scholarship_need = scholarshipNeed.trim();
    if (hoursPerWeek.trim()) goals.hours_per_week_available = hoursPerWeek.trim();

    return {
      class_name: className.trim() || null,
      board: board.trim() || null,
      marks,
      hobbies,
      achievements,
      goals,
      countries,
      budget: budget.trim() || null,
      date_of_birth: dateOfBirth.trim() || null,
      citizenship: citizenship.trim() || null,
      expected_graduation_year: expectedGradYear.trim() ? Number(expectedGradYear.trim()) : null,
      summer_availability: summerAvailability.trim() || null,
      program_format_preference: programFormatPref.trim() || null,
      onboarding_step: targetStep,
      is_complete: complete,
    };
  }

  async function saveDraft(nextStep: number, complete = false) {
    if (!token || !user) return;
    setSaving(true);
    setError(null);
    setSavedNotice(null);
    try {
      await studentApi.saveProfile(token, user.id, buildPayload(nextStep, complete));
      setStep(nextStep);
      setSavedNotice("Draft saved");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save draft");
    } finally {
      setSaving(false);
    }
  }

  async function handleRunProfiler() {
    if (!token || !user) return;
    setRunningProfiler(true);
    setError(null);
    try {
      await studentApi.saveProfile(token, user.id, buildPayload(6, true));
      const res = await studentApi.runProfiler(token, user.id, followUpAnswers);
      setProfilerData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Profiler failed");
    } finally {
      setRunningProfiler(false);
    }
  }

  if (!user) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center text-sm text-slate-500">
        Loading onboarding wizard...
      </div>
    );
  }

  const completenessScore = Math.min(
    100,
    (className.trim() ? 10 : 0) +
      (board.trim() ? 10 : 0) +
      (marksText.trim() ? 15 : 0) +
      (hobbiesText.trim() ? 15 : 0) +
      (achievementsText.trim() ? 10 : 0) +
      (activitiesText.trim() ? 10 : 0) +
      (primaryGoal.trim() ? 10 : 0) +
      (targetMajor.trim() ? 10 : 0) +
      (countriesText.trim() ? 5 : 0) +
      (budget.trim() ? 5 : 0)
  );
  const showApIbField =
    /ib|a-level|ap/i.test(board) || /us|usa|united states|uk/i.test(countriesText);

  const questions = profilerData?.profiler_output?.follow_up_questions || [];
  const needsFollowUp = Boolean(profilerData?.profiler_output?.needs_follow_up);

  return (
    <AppShell
      user={user}
      navItems={[
        { label: "Overview", href: "/student" },
        { label: "Onboarding", href: "/student/onboarding", active: true },
        { label: "Roadmap", href: "/student/roadmap" },
        { label: "College data", href: "/student/cds" },
        { label: "Settings", href: "/student/settings" },
      ]}
    >
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Profile Onboarding</h1>
          <p className="text-sm text-slate-600 mt-1">
            Step {step} of 6: {STEP_TITLES[step - 1]}
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {STEP_TITLES.map((title, idx) => {
            const s = idx + 1;
            return (
              <button
                key={title}
                type="button"
                onClick={() => setStep(s)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium border transition-colors ${
                  step === s
                    ? "bg-slate-900 text-white border-slate-900"
                    : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                }`}
              >
                {s}. {title}
              </button>
            );
          })}
        </div>

        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}
        {savedNotice && (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2 text-xs text-emerald-800">
            {savedNotice}
          </div>
        )}

        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>{STEP_TITLES[step - 1]}</CardTitle>
                <CardDescription>Your progress is saved as a draft and can be edited anytime.</CardDescription>
              </div>
              <div className="text-right">
                <div className="text-xs font-semibold text-slate-700">
                  Profile Completeness: {completenessScore}%
                </div>
                <div className="w-36 h-2 rounded-full bg-slate-200 overflow-hidden mt-1">
                  <div
                    className={`h-full ${completenessScore < 60 ? "bg-amber-500" : "bg-emerald-600"}`}
                    style={{ width: `${completenessScore}%` }}
                  />
                </div>
              </div>
            </div>
            {completenessScore < 60 && (
              <div className="mt-2 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
                Thin input gives generic output — add your subjects, hobbies, activities with roles, and specific goals for a deeply personalized report.
              </div>
            )}
          </CardHeader>
          <CardContent className="space-y-4">
            {step === 1 && (
              <>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <label className="text-sm font-medium text-slate-700">Class / Grade</label>
                    <Input
                      value={className}
                      onChange={(e) => setClassName(e.target.value)}
                      placeholder="e.g. Grade 11"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <label className="text-sm font-medium text-slate-700">Board / Curriculum</label>
                    <Input
                      value={board}
                      onChange={(e) => setBoard(e.target.value)}
                      placeholder="e.g. CBSE, IB, ICSE, AP"
                    />
                  </div>
                </div>
                <div className="space-y-1.5">
                  <label className="text-sm font-medium text-slate-700">
                    Subject Marks (one per line as Subject: Score)
                  </label>
                  <textarea
                    rows={4}
                    value={marksText}
                    onChange={(e) => setMarksText(e.target.value)}
                    placeholder={"Math: 95%\nPhysics: 92%\nComputer Science: 97%"}
                    className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900"
                  />
                </div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <label className="text-sm font-medium text-slate-700">Favourite Subjects</label>
                    <Input
                      value={favSubjectsText}
                      onChange={(e) => setFavSubjectsText(e.target.value)}
                      placeholder="e.g. Economics, Mathematics"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <label className="text-sm font-medium text-slate-700">Weak / Challenging Subjects</label>
                    <Input
                      value={weakSubjectsText}
                      onChange={(e) => setWeakSubjectsText(e.target.value)}
                      placeholder="e.g. Chemistry"
                    />
                  </div>
                </div>
                {showApIbField && (
                  <div className="space-y-1.5">
                    <label className="text-sm font-medium text-slate-700">
                      AP / IB HL-SL Subjects (if applicable)
                    </label>
                    <Input
                      value={apIbSubjectsText}
                      onChange={(e) => setApIbSubjectsText(e.target.value)}
                      placeholder="e.g. AP Microeconomics, AP Calculus BC, IB Math AA HL"
                    />
                  </div>
                )}
              </>
            )}

            {step === 2 && (
              <div className="space-y-4">
                <div className="space-y-1.5">
                  <label className="text-sm font-medium text-slate-700">
                    Hobbies &amp; 2–3 Key Interests (comma-separated)
                  </label>
                  <Input
                    value={hobbiesText}
                    onChange={(e) => setHobbiesText(e.target.value)}
                    placeholder="Stock markets, Debate, Open-source coding"
                  />
                </div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <label className="text-sm font-medium text-slate-700">Sports / Athletics</label>
                    <Input
                      value={sportsText}
                      onChange={(e) => setSportsText(e.target.value)}
                      placeholder="e.g. Varsity Football, Badminton"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <label className="text-sm font-medium text-slate-700">Weekly Free Hours Available</label>
                    <Input
                      value={hoursPerWeek}
                      onChange={(e) => setHoursPerWeek(e.target.value)}
                      placeholder="e.g. 8"
                    />
                  </div>
                </div>
              </div>
            )}

            {step === 3 && (
              <div className="space-y-4">
                <div className="space-y-1.5">
                  <label className="text-sm font-medium text-slate-700">
                    Achievements &amp; Projects (one per line)
                  </label>
                  <textarea
                    rows={3}
                    value={achievementsText}
                    onChange={(e) => setAchievementsText(e.target.value)}
                    placeholder={"Regional Science Fair Finalist\nBuilt a weather tracker app"}
                    className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900"
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-sm font-medium text-slate-700">
                    Current Activities (include role &amp; duration, one per line)
                  </label>
                  <textarea
                    rows={3}
                    value={activitiesText}
                    onChange={(e) => setActivitiesText(e.target.value)}
                    placeholder={"School MUN Club — Secretary (2 years)\nCommunity Tutoring — Volunteer (6 months)"}
                    className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900"
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-sm font-medium text-slate-700">Leadership Roles</label>
                  <Input
                    value={leadershipText}
                    onChange={(e) => setLeadershipText(e.target.value)}
                    placeholder="e.g. Debate Captain, House Vice-Captain"
                  />
                </div>
              </div>
            )}

            {step === 4 && (
              <div className="space-y-4">
                <div className="space-y-1.5">
                  <label className="text-sm font-medium text-slate-700">Primary Career / Study Goal</label>
                  <Input
                    value={primaryGoal}
                    onChange={(e) => setPrimaryGoal(e.target.value)}
                    placeholder="e.g. Study AI/Computer Science and build robotics systems"
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-sm font-medium text-slate-700">Target Major / Field</label>
                  <Input
                    value={targetMajor}
                    onChange={(e) => setTargetMajor(e.target.value)}
                    placeholder="e.g. Computer Science, Biomedical Engineering"
                  />
                </div>
                {(() => {
                  const g = primaryGoal.toLowerCase();
                  const m = targetMajor.toLowerCase();
                  const domains: Record<string, string[]> = {
                    medicine: ["medicine", "doctor", "mbbs", "pre-med", "physician", "surgeon"],
                    tech: ["computer science", "software", "ai", "robotics", "data science", "coding"],
                    finance: ["finance", "investment", "banking", "accounting", "actuarial"],
                    law: ["law", "lawyer", "attorney", "legal"],
                  };
                  const gDom = Object.entries(domains).filter(([, kws]) => kws.some((k) => g.includes(k))).map(([d]) => d);
                  const mDom = Object.entries(domains).filter(([, kws]) => kws.some((k) => m.includes(k))).map(([d]) => d);
                  const conflict = gDom.length > 0 && mDom.length > 0 && !gDom.some((d) => mDom.includes(d));
                  return conflict ? (
                    <div className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-900">
                      <strong>Warning:</strong> Your career goal ({gDom.join("/")}) and target major ({mDom.join("/")}) appear to point to different fields. Please confirm this is intentional before generating your planner.
                    </div>
                  ) : null;
                })()}
              </div>
            )}

            {step === 5 && (
              <div className="space-y-4">
                <div className="space-y-1.5">
                  <label className="text-sm font-medium text-slate-700">
                    Preferred Countries (comma-separated)
                  </label>
                  <Input
                    value={countriesText}
                    onChange={(e) => setCountriesText(e.target.value)}
                    placeholder="India, USA, UK, Singapore"
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-sm font-medium text-slate-700">Annual Budget Range</label>
                  <Input
                    value={budget}
                    onChange={(e) => setBudget(e.target.value)}
                    placeholder="e.g. Under $25,000/year or Need scholarship"
                  />
                </div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <label className="text-sm font-medium text-slate-700">Date of Birth</label>
                    <Input
                      type="date"
                      value={dateOfBirth}
                      onChange={(e) => setDateOfBirth(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <label className="text-sm font-medium text-slate-700">Citizenship</label>
                    <Input
                      value={citizenship}
                      onChange={(e) => setCitizenship(e.target.value)}
                      placeholder="e.g. Indian"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <label className="text-sm font-medium text-slate-700">Expected Graduation Year</label>
                    <Input
                      type="number"
                      min={2025}
                      max={2040}
                      value={expectedGradYear}
                      onChange={(e) => setExpectedGradYear(e.target.value)}
                      placeholder="e.g. 2028"
                    />
                    {(() => {
                      const match = className.match(/\b(9|10|11|12)\b/);
                      const entered = Number(expectedGradYear.trim());
                      if (!match || !expectedGradYear.trim() || !Number.isFinite(entered)) return null;
                      const gradeNum = Number(match[1]);
                      const now = new Date();
                      const expected = now.getFullYear() + (13 - gradeNum);
                      if (Math.abs(entered - expected) >= 1) {
                        return (
                          <p className="rounded border border-amber-300 bg-amber-50 px-2 py-1 text-[11px] text-amber-900">
                            Mismatch: Class {gradeNum} normally graduates around <strong>{expected}</strong>, not <strong>{entered}</strong>. Wrong graduation year can exclude eligible programmes.
                          </p>
                        );
                      }
                      return null;
                    })()}
                  </div>
                  <div className="space-y-1.5">
                    <label className="text-sm font-medium text-slate-700">Summer Availability</label>
                    <Input
                      value={summerAvailability}
                      onChange={(e) => setSummerAvailability(e.target.value)}
                      placeholder="e.g. June–July, 4 weeks"
                    />
                  </div>
                  <div className="space-y-1.5 sm:col-span-2">
                    <label className="text-sm font-medium text-slate-700">Programme Format Preference</label>
                    <Input
                      value={programFormatPref}
                      onChange={(e) => setProgramFormatPref(e.target.value)}
                      placeholder="e.g. In-person, Online, or Hybrid"
                    />
                  </div>
                </div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <label className="text-sm font-medium text-slate-700">Scholarship Need</label>
                    <Input
                      value={scholarshipNeed}
                      onChange={(e) => setScholarshipNeed(e.target.value)}
                      placeholder="e.g. Full scholarship / Partial aid / None"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <label className="text-sm font-medium text-slate-700">Standardized Test Status</label>
                    <Input
                      value={testStatusText}
                      onChange={(e) => setTestStatusText(e.target.value)}
                      placeholder="e.g. SAT planned May, IELTS not taken"
                    />
                  </div>
                </div>
              </div>
            )}

            {step === 6 && (
              <div className="space-y-4">
                <p className="text-sm text-slate-600">
                  Run the Profiler agent to structure your profile and check if any clarifying
                  follow-up questions are needed before generating your report.
                </p>

                <Button onClick={handleRunProfiler} disabled={runningProfiler}>
                  {runningProfiler ? "Running Profiler agent..." : "Run Profiler Check"}
                </Button>

                {needsFollowUp && questions.length > 0 && (
                  <div className="space-y-3 rounded-lg border border-amber-200 bg-amber-50 p-4">
                    <p className="text-sm font-medium text-amber-900">
                      Follow-up questions to clarify your goals:
                    </p>
                    {questions.map((q, idx) => (
                      <div key={idx} className="space-y-1">
                        <label className="text-xs font-medium text-slate-800">{q}</label>
                        <Input
                          value={followUpAnswers[q] || ""}
                          onChange={(e) =>
                            setFollowUpAnswers((prev) => ({ ...prev, [q]: e.target.value }))
                          }
                          placeholder="Your answer..."
                        />
                      </div>
                    ))}
                    <Button variant="outline" size="sm" onClick={handleRunProfiler} disabled={runningProfiler}>
                      {runningProfiler ? "Updating..." : "Submit Follow-up Answers"}
                    </Button>
                  </div>
                )}

                {profilerData && !needsFollowUp && (
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
                    Profiler check complete. You are ready to generate your basic report on the
                    Overview page.
                  </div>
                )}
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2 pt-4 border-t border-slate-100">
              <div className="flex gap-2">
                {step > 1 && (
                  <Button
                    type="button"
                    variant="outline"
                    disabled={saving}
                    onClick={() => saveDraft(step - 1, false)}
                  >
                    Back
                  </Button>
                )}
                <Button
                  type="button"
                  variant="outline"
                  disabled={saving}
                  onClick={() => saveDraft(step, step === 6)}
                >
                  {saving ? "Saving..." : "Save Draft"}
                </Button>
              </div>

              {step < 6 ? (
                <Button
                  type="button"
                  disabled={saving}
                  onClick={() => saveDraft(step + 1, false)}
                >
                  Save &amp; Next
                </Button>
              ) : (
                <Button type="button" onClick={() => router.push("/student")}>
                  Go to Report Overview
                </Button>
              )}
            </div>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
