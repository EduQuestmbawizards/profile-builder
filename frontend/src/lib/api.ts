export interface UserMe {
  id: string;
  role: "student" | "counsellor" | "admin";
  name: string;
  email: string;
  counsellor_status: "pending" | "approved" | "rejected" | null;
  is_minor: boolean;
  consent_status: "not_required" | "pending" | "verified";
  is_active: boolean;
  counsellor_id: string | null;
  counsellor_name: string | null;
}

export interface AdminOverview {
  total_students: number;
  total_counsellors: number;
  pending_counsellor_approvals: number;
  pending_consents: number;
  total_reports: number;
}

export interface AdminUserRow {
  id: string;
  role: "student" | "counsellor" | "admin";
  name: string;
  email: string;
  counsellor_status: "pending" | "approved" | "rejected" | null;
  is_minor: boolean;
  consent_status: "not_required" | "pending" | "verified";
  is_active: boolean;
  created_at: string;
}

export interface AdminUserListResponse {
  items: AdminUserRow[];
  total: number;
  page: number;
  page_size: number;
}

export interface AdminUserDetail {
  user: AdminUserRow;
  profile: {
    student_id: string;
    class_name: string | null;
    board: string | null;
    marks: Record<string, unknown>;
    hobbies: unknown[];
    achievements: unknown[];
    goals: Record<string, unknown>;
    countries: unknown[];
    budget: string | null;
  } | null;
  reports: {
    id: string;
    student_id: string;
    status: "draft" | "published";
    requires_review: boolean;
    version: number;
    created_at: string;
  }[];
  roadmap_tasks: {
    id: string;
    title: string;
    due_date: string | null;
    status: string;
  }[];
  consent_records: {
    id: string;
    guardian_name: string;
    guardian_email: string;
    verified_at: string | null;
    token_expires_at: string;
    created_at: string;
  }[];
  linked_counsellor: {
    id: string;
    name: string;
    email: string;
    is_active: boolean;
    counsellor_status: string | null;
  } | null;
  assigned_students: {
    id: string;
    name: string;
    email: string;
    is_active: boolean;
    consent_status: string | null;
  }[];
}

export interface InviteCode {
  id: string;
  code: string;
  max_uses: number;
  uses_count: number;
  expires_at: string | null;
  is_active: boolean;
  created_at: string;
}

export interface AssignedStudent {
  id: string;
  name: string;
  email: string;
  consent_status: string;
  linked_at: string;
}

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  token?: string
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) {
        message = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export function getDestinationForUser(user: UserMe): string {
  if (user.role === "admin") {
    return "/admin";
  }
  if (user.role === "student") {
    if (user.consent_status === "pending") {
      return "/pending-consent";
    }
    return "/student";
  }
  if (user.role === "counsellor") {
    if (user.counsellor_status !== "approved") {
      return "/pending-approval";
    }
    return "/counsellor";
  }
  return "/login";
}

export const api = {
  instantSignup: (payload: {
    role: "student" | "counsellor";
    name: string;
    email: string;
    password: string;
    is_minor: boolean;
    guardian_name?: string;
    guardian_email?: string;
    invite_code?: string;
  }) =>
    apiRequest<UserMe>("/api/auth/signup", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  bootstrap: (
    token: string,
    payload: {
      role: "student" | "counsellor";
      name: string;
      is_minor: boolean;
      guardian_name?: string;
      guardian_email?: string;
      invite_code?: string;
    }
  ) =>
    apiRequest<UserMe>(
      "/api/auth/bootstrap",
      { method: "POST", body: JSON.stringify(payload) },
      token
    ),

  me: (token: string) => apiRequest<UserMe>("/api/auth/me", { method: "GET" }, token),

  verifyConsent: (token: string, confirmed: boolean) =>
    apiRequest<{ status: string; message: string }>("/api/consent/verify", {
      method: "POST",
      body: JSON.stringify({ token, confirmed }),
    }),

  resendConsent: (accessToken: string) =>
    apiRequest<{ status: string; message: string }>(
      "/api/consent/resend",
      { method: "POST" },
      accessToken
    ),

  createInviteCode: (accessToken: string, maxUses = 25, expiresInDays = 30) =>
    apiRequest<InviteCode>(
      "/api/counsellor/invite-codes",
      {
        method: "POST",
        body: JSON.stringify({ max_uses: maxUses, expires_in_days: expiresInDays }),
      },
      accessToken
    ),

  listInviteCodes: (accessToken: string) =>
    apiRequest<InviteCode[]>("/api/counsellor/invite-codes", { method: "GET" }, accessToken),

  listAssignedStudents: (accessToken: string) =>
    apiRequest<AssignedStudent[]>("/api/counsellor/students", { method: "GET" }, accessToken),

  adminOverview: (accessToken: string) =>
    apiRequest<AdminOverview>("/api/admin/overview", { method: "GET" }, accessToken),

  adminUsers: (
    accessToken: string,
    params: { search?: string; role?: string; status?: string; page?: number; page_size?: number }
  ) => {
    const qs = new URLSearchParams();
    if (params.search) qs.set("search", params.search);
    if (params.role) qs.set("role", params.role);
    if (params.status) qs.set("status", params.status);
    if (params.page) qs.set("page", String(params.page));
    if (params.page_size) qs.set("page_size", String(params.page_size));
    return apiRequest<AdminUserListResponse>(
      `/api/admin/users?${qs.toString()}`,
      { method: "GET" },
      accessToken
    );
  },

  adminUserDetail: (accessToken: string, userId: string) =>
    apiRequest<AdminUserDetail>(`/api/admin/users/${userId}`, { method: "GET" }, accessToken),

  adminApproveCounsellor: (accessToken: string, counsellorId: string) =>
    apiRequest<{ status: string; message: string }>(
      `/api/admin/counsellors/${counsellorId}/approve`,
      { method: "POST" },
      accessToken
    ),

  adminRejectCounsellor: (accessToken: string, counsellorId: string) =>
    apiRequest<{ status: string; message: string }>(
      `/api/admin/counsellors/${counsellorId}/reject`,
      { method: "POST" },
      accessToken
    ),

  adminAssignStudent: (accessToken: string, studentId: string, counsellorId: string) =>
    apiRequest<{ status: string; message: string }>(
      "/api/admin/assignments",
      {
        method: "POST",
        body: JSON.stringify({ student_id: studentId, counsellor_id: counsellorId }),
      },
      accessToken
    ),

  adminUnassignStudent: (accessToken: string, studentId: string, counsellorId: string) =>
    apiRequest<{ status: string; message: string }>(
      "/api/admin/assignments",
      {
        method: "DELETE",
        body: JSON.stringify({ student_id: studentId, counsellor_id: counsellorId }),
      },
      accessToken
    ),

  adminRevokeUser: (accessToken: string, userId: string) =>
    apiRequest<{ status: string; message: string }>(
      `/api/admin/users/${userId}/revoke`,
      { method: "POST" },
      accessToken
    ),

  adminRestoreUser: (accessToken: string, userId: string) =>
    apiRequest<{ status: string; message: string }>(
      `/api/admin/users/${userId}/restore`,
      { method: "POST" },
      accessToken
    ),
};


export interface StudentProfileData {
  student_id: string;
  class_name: string | null;
  board: string | null;
  marks: Record<string, string>;
  hobbies: string[];
  achievements: string[];
  goals: Record<string, string>;
  countries: string[];
  budget: string | null;
  onboarding_step: number;
  is_complete: boolean;
  date_of_birth?: string | null;
  citizenship?: string | null;
  expected_graduation_year?: number | null;
  summer_availability?: string | null;
  program_format_preference?: string | null;
}

export interface ProfilerRunData {
  profiler_output: {
    structured_profile?: Record<string, unknown>;
    needs_follow_up?: boolean;
    follow_up_questions?: string[];
  };
  follow_up_answers: Record<string, string>;
}

export interface VerifiedOpportunityItem {
  category: string;
  name: string;
  source_url: string;
  verified_on: string;
  deadline: string;
  fee: string;
  eligibility: string;
  summary: string;
}

export interface CollegeRecommendationItem {
  tier: "dream" | "target" | "safe";
  name: string;
  scholarships: string[];
  source_url: string;
  verified_on: string;
  notes: string;
}

export interface RoadmapStepItem {
  month: string;
  step: string;
  how_to_achieve: string;
  source_url?: string | null;
  verified_on?: string | null;
}

export interface ReportV2SectionData {
  section_id: string;
  title: string;
  section_class: "S" | "P" | "V" | "T";
  status: "pending" | "running" | "completed" | "failed";
  payload: Record<string, unknown>;
  quality_score?: {
    overall?: number;
    passed?: boolean;
    feedback?: string;
  };
  edited_by_counsellor?: boolean;
  hidden?: boolean;
  sort_order?: number;
  error_reason?: string | null;
}

export interface StudentReportData {
  id: string;
  student_id: string;
  status: "draft" | "published";
  requires_review: boolean;
  sections: {
    schema_version?: number;
    sections_order?: string[];
    sections_v2?: Record<string, ReportV2SectionData>;
    field_overview?: {
      title?: string;
      theory?: string;
      scope?: string;
      careers?: string[];
    };
    profile_analysis?: {
      title?: string;
      strengths?: string[];
      gaps?: string[];
      summary?: string;
    };
    competitions?: VerifiedOpportunityItem[];
    internships?: VerifiedOpportunityItem[];
    summer_programs?: VerifiedOpportunityItem[];
    projects_and_research?: VerifiedOpportunityItem[];
    colleges?: CollegeRecommendationItem[];
    roadmap?: RoadmapStepItem[];
  };
  version: number;
  created_at: string;
}

export async function generateBasicReportStream(
  accessToken: string,
  studentId: string,
  onStep: (step: string) => void,
  sectionName?: string
): Promise<StudentReportData> {
  const qs = sectionName ? `?mode=section&name=${encodeURIComponent(sectionName)}` : "";
  const res = await fetch(`${API_URL}/api/students/${studentId}/reports/generate${qs}`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${accessToken}`,
    },
  });

  if (!res.ok) {
    let message = `Generation failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) {
        message = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // ignore
    }
    throw new Error(message);
  }

  if (!res.body) {
    throw new Error("Streaming response is unavailable");
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finalReport: StudentReportData | null = null;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n\n");
    buffer = lines.pop() || "";

    for (const chunk of lines) {
      const line = chunk.trim();
      if (!line.startsWith("data: ")) continue;
      const event = JSON.parse(line.slice(6));
      if (event.type === "step" && event.step) {
        onStep(event.step);
      } else if (event.type === "error") {
        throw new Error(event.message || "Report generation failed. Please retry.");
      } else if (event.type === "done" && event.report) {
        finalReport = event.report as StudentReportData;
      }
    }
  }

  if (!finalReport) {
    throw new Error("Report generation did not complete. Please retry.");
  }
  return finalReport;
}

export const studentApi = {
  getProfile: (accessToken: string, studentId: string) =>
    apiRequest<StudentProfileData>(`/api/students/${studentId}/profile`, { method: "GET" }, accessToken),

  saveProfile: (
    accessToken: string,
    studentId: string,
    payload: Omit<StudentProfileData, "student_id">
  ) =>
    apiRequest<StudentProfileData>(
      `/api/students/${studentId}/profile`,
      { method: "PUT", body: JSON.stringify(payload) },
      accessToken
    ),

  getProfiler: (accessToken: string, studentId: string) =>
    apiRequest<ProfilerRunData>(`/api/students/${studentId}/profiler`, { method: "GET" }, accessToken),

  runProfiler: (
    accessToken: string,
    studentId: string,
    followUpAnswers: Record<string, string>
  ) =>
    apiRequest<ProfilerRunData>(
      `/api/students/${studentId}/profiler`,
      { method: "POST", body: JSON.stringify({ follow_up_answers: followUpAnswers }) },
      accessToken
    ),

  listReports: (accessToken: string, studentId: string) =>
    apiRequest<StudentReportData[]>(`/api/students/${studentId}/reports`, { method: "GET" }, accessToken),

  getReportItem: (
    accessToken: string,
    studentId: string,
    reportId: string,
    category: string,
    itemIndex: number
  ) =>
    apiRequest<{ report_id: string; category: string; item_index: number; item: Record<string, unknown> }>(
      `/api/students/${studentId}/reports/${reportId}/items/${category}/${itemIndex}`,
      { method: "GET" },
      accessToken
    ),

  askReportItem: (
    accessToken: string,
    studentId: string,
    reportId: string,
    category: string,
    itemIndex: number,
    question: string
  ) =>
    apiRequest<{ answer: string; sources: string[]; cache_status: string }>(
      `/api/students/${studentId}/reports/${reportId}/items/${category}/${itemIndex}/ask`,
      { method: "POST", body: JSON.stringify({ question }) },
      accessToken
    ),

  listRoadmap: (accessToken: string, studentId: string) =>
    apiRequest<RoadmapTaskData[]>(`/api/students/${studentId}/roadmap`, { method: "GET" }, accessToken),

  createRoadmapTask: (
    accessToken: string,
    studentId: string,
    payload: { title: string; due_date?: string | null; status?: "todo" | "in_progress" | "done" }
  ) =>
    apiRequest<RoadmapTaskData>(
      `/api/students/${studentId}/roadmap`,
      { method: "POST", body: JSON.stringify(payload) },
      accessToken
    ),

  updateRoadmapTask: (
    accessToken: string,
    studentId: string,
    taskId: string,
    payload: { title?: string; due_date?: string | null; status?: "todo" | "in_progress" | "done" }
  ) =>
    apiRequest<RoadmapTaskData>(
      `/api/students/${studentId}/roadmap/${taskId}`,
      { method: "PATCH", body: JSON.stringify(payload) },
      accessToken
    ),

  deleteRoadmapTask: (accessToken: string, studentId: string, taskId: string) =>
    apiRequest<void>(`/api/students/${studentId}/roadmap/${taskId}`, { method: "DELETE" }, accessToken),
};

export interface RoadmapTaskData {
  id: string;
  student_id: string;
  title: string;
  due_date: string | null;
  status: "todo" | "in_progress" | "done";
  opportunity_id: string | null;
  created_at: string;
  updated_at: string;
}


export interface CounsellorNoteData {
  id: string;
  counsellor_id: string;
  student_id: string;
  body: string;
  created_at: string;
  updated_at: string;
}

export interface UpcomingDeadlineData {
  student_id: string;
  student_name: string;
  source: string;
  title: string;
  due_date: string;
  status: string;
}

export const counsellorApi = {
  getStudentDetail: (accessToken: string, studentId: string) =>
    apiRequest<{
      student: Record<string, unknown>;
      profile: Record<string, unknown> | null;
      reports: StudentReportData[];
      roadmap: RoadmapTaskData[];
      notes: CounsellorNoteData[];
    }>(`/api/counsellor/students/${studentId}`, { method: "GET" }, accessToken),

  updateReportSections: (
    accessToken: string,
    studentId: string,
    reportId: string,
    sections: Record<string, unknown>
  ) =>
    apiRequest<StudentReportData>(
      `/api/counsellor/students/${studentId}/reports/${reportId}`,
      { method: "PUT", body: JSON.stringify({ sections }) },
      accessToken
    ),

  publishReport: (accessToken: string, studentId: string, reportId: string) =>
    apiRequest<StudentReportData>(
      `/api/counsellor/students/${studentId}/reports/${reportId}/publish`,
      { method: "POST" },
      accessToken
    ),

  createNote: (accessToken: string, studentId: string, body: string) =>
    apiRequest<CounsellorNoteData>(
      `/api/counsellor/students/${studentId}/notes`,
      { method: "POST", body: JSON.stringify({ body }) },
      accessToken
    ),

  deleteNote: (accessToken: string, studentId: string, noteId: string) =>
    apiRequest<void>(
      `/api/counsellor/students/${studentId}/notes/${noteId}`,
      { method: "DELETE" },
      accessToken
    ),

  listDeadlines: (accessToken: string) =>
    apiRequest<UpcomingDeadlineData[]>("/api/counsellor/deadlines", { method: "GET" }, accessToken),
};


export async function downloadReportPdf(
  accessToken: string,
  studentId: string,
  reportId: string
): Promise<void> {
  const apiBase = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
  const res = await fetch(`${apiBase}/api/students/${studentId}/reports/${reportId}/pdf`, {
    method: "GET",
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  if (!res.ok) {
    throw new Error("Unable to export PDF right now.");
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `profile-report-${reportId}.pdf`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function deleteOwnAccount(accessToken: string): Promise<void> {
  return apiRequest<void>("/api/auth/account", { method: "DELETE" }, accessToken);
}

export interface ScopedAskResponse {
  thread_id: string;
  message_id: string;
  answer: string;
  sources: string[];
  chunks_used?: number;
}

export async function askScopedReportPointStream(
  accessToken: string,
  studentId: string,
  reportId: string,
  body: {
    scope: { section_id: string; item_id?: string; point_title?: string };
    message: string;
    thread_id?: string;
  },
  onStep?: (step: string) => void
): Promise<ScopedAskResponse> {
  const res = await fetch(`${API_URL}/api/students/${studentId}/reports/${reportId}/ask`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${accessToken}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  });
  if (!res.ok || !res.body) {
    throw new Error("Unable to answer right now. Please retry.");
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let donePayload: ScopedAskResponse | null = null;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const chunks = buffer.split("\n\n");
    buffer = chunks.pop() || "";
    for (const chunk of chunks) {
      for (const line of chunk.split("\n")) {
        if (!line.startsWith("data: ")) continue;
        const evt = JSON.parse(line.slice(6));
        if (evt.type === "step" && onStep) onStep(String(evt.step || ""));
        if (evt.type === "error") throw new Error(String(evt.message || "Ask AI failed"));
        if (evt.type === "done") donePayload = evt as ScopedAskResponse;
      }
    }
  }
  if (!donePayload) throw new Error("Ask AI did not finish");
  return donePayload;
}

export interface ChatThreadData {
  id: string;
  section_id: string;
  item_id: string;
  point_title: string;
  created_at: string;
  updated_at: string;
  messages: {
    id: string;
    role: "user" | "assistant";
    content: string;
    sources: string[];
    created_at: string;
  }[];
}

export const reportV2Api = {
  listChats: (accessToken: string, studentId: string, reportId: string) =>
    apiRequest<{ threads: ChatThreadData[] }>(
      `/api/students/${studentId}/reports/${reportId}/chats`,
      { method: "GET" },
      accessToken
    ),
  editCounsellorSection: (
    accessToken: string,
    studentId: string,
    reportId: string,
    sectionId: string,
    body: { payload?: Record<string, unknown>; hidden?: boolean }
  ) =>
    apiRequest<{ status: string; section_id: string; edited_by_counsellor: boolean }>(
      `/api/counsellor/students/${studentId}/reports/${reportId}/sections/${sectionId}`,
      { method: "PATCH", body: JSON.stringify(body) },
      accessToken
    ),
  listContentBlocks: (accessToken: string) =>
    apiRequest<{ items: Record<string, unknown>[] }>("/api/admin/content-blocks", { method: "GET" }, accessToken),
  upsertContentBlock: (accessToken: string, key: string, body: { title: string; body: string }) =>
    apiRequest<Record<string, unknown>>(
      `/api/admin/content-blocks/${key}`,
      { method: "PUT", body: JSON.stringify(body) },
      accessToken
    ),
  listCuratedResources: (accessToken: string) =>
    apiRequest<{ items: Record<string, unknown>[] }>("/api/admin/curated-resources", { method: "GET" }, accessToken),
  createCuratedResource: (accessToken: string, body: Record<string, unknown>) =>
    apiRequest<Record<string, unknown>>(
      "/api/admin/curated-resources",
      { method: "POST", body: JSON.stringify(body) },
      accessToken
    ),
  deleteCuratedResource: (accessToken: string, id: string) =>
    apiRequest<{ status: string }>(`/api/admin/curated-resources/${id}`, { method: "DELETE" }, accessToken),
};
