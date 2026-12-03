import { apiRequest, getApiBaseUrl } from "@/lib/api/client";

export type ApplicationStatus =
  | "Discovered"
  | "Analyzed"
  | "Resume Generated"
  | "Awaiting Approval"
  | "Ready to Apply"
  | "Submitted"
  | "Under Review"
  | "Interview Scheduled"
  | "Rejected"
  | "Withdrawn"
  | "Failed"
  | "Confirmation Pending";

export type TrackingStatus =
  | "Awaiting Approval"
  | "Ready to Apply"
  | "Submitted"
  | "Under Review"
  | "Interview Scheduled"
  | "Rejected"
  | "Withdrawn"
  | "Failed";

export type MockScenario =
  | "standard"
  | "captcha"
  | "auth_wall"
  | "ambiguous_confirmation";

export interface DetectedFormField {
  name: string;
  label: string;
  field_type: string;
  required: boolean;
  mapped_to: string | null;
  value_preview: string | null;
  needs_user_input: boolean;
}

export interface UnknownQuestionItem {
  key: string;
  label: string;
  field_type: string;
  required: boolean;
  options: string[];
  answer: string;
}

export interface LegalDeclarationItem {
  key: string;
  label: string;
  required: boolean;
  accepted: boolean;
}

export interface ApplicationStepLog {
  step: string;
  status: "ok" | "warning" | "blocked" | "error";
  message: string;
  timestamp: string;
}

export interface ApplicationActivityLog {
  id: string;
  application_id: string;
  event_type: string;
  from_status: string | null;
  to_status: string | null;
  message: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface ApplicationJobSummary {
  id: string;
  title: string;
  company_name: string;
  description?: string | null;
  location: string | null;
  employment_type: string | null;
  application_url: string;
  primary_source_name: string;
}

export interface ApplicationPipelineCandidate {
  job: ApplicationJobSummary;
  application_id: string | null;
  computed_stage: ApplicationStatus;
  has_match_analysis: boolean;
  has_customized_resume: boolean;
  customized_resume_version_id: string | null;
  has_cover_letter: boolean;
  cover_letter_version_id: string | null;
  confirmation_id: string | null;
  submitted_at: string | null;
}

export interface JobApplicationRecord {
  id: string;
  job_id: string;
  job: ApplicationJobSummary;
  customized_resume_version_id: string | null;
  cover_letter_version_id: string | null;
  customized_resume_version_number?: number | null;
  cover_letter_version_number?: number | null;
  match_score?: number | null;
  notes?: string | null;
  status: ApplicationStatus;
  adapter_name: string;
  target_url: string;
  is_test_mode: boolean;
  automation_supported: boolean;
  execution_mode: "playwright" | "manual";
  blocked_reason: string | null;
  detected_fields: DetectedFormField[];
  filled_payload: Record<string, string>;
  unknown_questions: UnknownQuestionItem[];
  legal_declarations: LegalDeclarationItem[];
  resume_attached: boolean;
  cover_letter_attached: boolean;
  user_approved: boolean;
  approved_at: string | null;
  confirmation_id: string | null;
  confirmation_message: string | null;
  confirmation_url: string | null;
  submitted_at: string | null;
  last_error: string | null;
  step_logs: ApplicationStepLog[];
  created_at: string;
  updated_at: string;
}

export interface ApplicationAdapterInfo {
  name: string;
  label: string;
  tested_and_supported: boolean;
  notes: string;
}

export interface DashboardStats {
  discovered_jobs_count: number;
  master_resume_versions_count: number;
  has_master_resume: boolean;
  connected_sources_count: number;
  enabled_sources_count: number;
  match_analyses_count: number;
  customized_resumes_count: number;
  cover_letters_count: number;
  total_applications_count: number;
  submitted_applications_count: number;
  under_review_count: number;
  interview_scheduled_count: number;
  awaiting_approval_count: number;
  status_breakdown: Record<string, number>;
}

export interface ApplicationQueryParams {
  q?: string;
  company?: string;
  status?: string;
  date_from?: string;
  date_to?: string;
}

export function fetchDashboardStats(): Promise<DashboardStats> {
  return apiRequest<DashboardStats>("/api/v1/applications/stats");
}

export function fetchApplicationAdapters(): Promise<ApplicationAdapterInfo[]> {
  return apiRequest<ApplicationAdapterInfo[]>("/api/v1/applications/adapters");
}

export function fetchApplicationPipeline(): Promise<ApplicationPipelineCandidate[]> {
  return apiRequest<ApplicationPipelineCandidate[]>("/api/v1/applications/pipeline");
}

export function fetchApplications(
  params: ApplicationQueryParams = {},
): Promise<JobApplicationRecord[]> {
  const qs = new URLSearchParams();
  if (params.q?.trim()) qs.set("q", params.q.trim());
  if (params.company?.trim()) qs.set("company", params.company.trim());
  if (params.status?.trim()) qs.set("status", params.status.trim());
  if (params.date_from?.trim()) qs.set("date_from", params.date_from.trim());
  if (params.date_to?.trim()) qs.set("date_to", params.date_to.trim());
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<JobApplicationRecord[]>(`/api/v1/applications${suffix}`);
}

export function prepareJobApplication(payload: {
  job_id: string;
  customized_resume_version_id?: string;
  cover_letter_version_id?: string;
  test_mode: boolean;
  mock_scenario?: MockScenario;
}): Promise<JobApplicationRecord> {
  return apiRequest<JobApplicationRecord>("/api/v1/applications/prepare", {
    method: "POST",
    body: payload,
  });
}

export function approveJobApplication(
  applicationId: string,
  payload: {
    answers: Record<string, string>;
    accepted_legal_keys: string[];
    approve: boolean;
  },
): Promise<JobApplicationRecord> {
  return apiRequest<JobApplicationRecord>(
    `/api/v1/applications/${encodeURIComponent(applicationId)}/approve`,
    {
      method: "POST",
      body: payload,
    },
  );
}

export function submitApprovedJobApplication(
  applicationId: string,
): Promise<JobApplicationRecord> {
  return apiRequest<JobApplicationRecord>(
    `/api/v1/applications/${encodeURIComponent(applicationId)}/submit`,
    {
      method: "POST",
    },
  );
}

export function recordManualSubmission(
  applicationId: string,
  payload: {
    confirmation_id?: string;
    confirmation_message?: string;
    confirmation_url?: string;
    pending_verification?: boolean;
  },
): Promise<JobApplicationRecord> {
  return apiRequest<JobApplicationRecord>(
    `/api/v1/applications/${encodeURIComponent(applicationId)}/manual-submit`,
    {
      method: "POST",
      body: payload,
    },
  );
}

export function confirmPendingApplication(
  applicationId: string,
  payload: {
    confirmation_id?: string;
    confirmation_message: string;
    confirmation_url?: string;
  },
): Promise<JobApplicationRecord> {
  return apiRequest<JobApplicationRecord>(
    `/api/v1/applications/${encodeURIComponent(applicationId)}/confirm`,
    {
      method: "POST",
      body: payload,
    },
  );
}

export function updateApplicationStatus(
  applicationId: string,
  payload: { status: TrackingStatus; note?: string },
): Promise<JobApplicationRecord> {
  return apiRequest<JobApplicationRecord>(
    `/api/v1/applications/${encodeURIComponent(applicationId)}/status`,
    {
      method: "PATCH",
      body: payload,
    },
  );
}

export function updateApplicationNotes(
  applicationId: string,
  notes: string,
): Promise<JobApplicationRecord> {
  return apiRequest<JobApplicationRecord>(
    `/api/v1/applications/${encodeURIComponent(applicationId)}/notes`,
    {
      method: "PATCH",
      body: { notes },
    },
  );
}

export function fetchApplicationActivityLogs(
  applicationId: string,
): Promise<ApplicationActivityLog[]> {
  return apiRequest<ApplicationActivityLog[]>(
    `/api/v1/applications/${encodeURIComponent(applicationId)}/activity`,
  );
}

export function getApplicationExactResumeDownloadUrl(
  applicationId: string,
  format: "pdf" | "docx",
): string {
  return `${getApiBaseUrl()}/api/v1/applications/${encodeURIComponent(applicationId)}/resume/download?format=${format}`;
}
