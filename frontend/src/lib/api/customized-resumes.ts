import { apiRequest, getApiBaseUrl } from "@/lib/api/client";
import type { StructuredResumeData } from "@/lib/api/master-resume";

export type CustomizedTemplateName = "ats_classic" | "ats_modern";

export type RegeneratableSection =
  | "professional_summary"
  | "skills"
  | "work_experience"
  | "internships"
  | "projects";

export interface CustomizedResumeVersionSummary {
  id: string;
  customized_resume_id: string;
  job_id: string;
  master_resume_version_id: string;
  version_number: number;
  source_type: string;
  change_note: string | null;
  template_name: CustomizedTemplateName;
  generation_provider: string;
  model_name: string;
  is_active: boolean;
  created_at: string;
}

export interface CustomizedResumeVersionDetail extends CustomizedResumeVersionSummary {
  section_order: string[];
  target_keywords: string[];
  matched_keywords: string[];
  ats_notes: string[];
  structured_data: StructuredResumeData;
}

export interface CustomizedResumeJobInfo {
  id: string;
  title: string;
  company_name: string;
  location: string | null;
  employment_type: string | null;
  application_url: string;
}

export interface CustomizedResumeDetailResponse {
  has_customized_resume: boolean;
  customized_resume_id: string | null;
  master_resume_version_id: string | null;
  job: CustomizedResumeJobInfo;
  active_version: CustomizedResumeVersionDetail | null;
  versions: CustomizedResumeVersionSummary[];
}

export interface CustomizedResumeListItem {
  customized_resume_id: string;
  job: CustomizedResumeJobInfo;
  master_resume_version_id: string;
  active_version: CustomizedResumeVersionSummary;
}

export function fetchCustomizedResumes(): Promise<CustomizedResumeListItem[]> {
  return apiRequest<CustomizedResumeListItem[]>("/api/v1/customized-resumes");
}

export function fetchCustomizedResumeByJob(
  jobId: string,
): Promise<CustomizedResumeDetailResponse> {
  return apiRequest<CustomizedResumeDetailResponse>(
    `/api/v1/customized-resumes/by-job/${encodeURIComponent(jobId)}`,
  );
}

export function generateCustomizedResume(payload: {
  job_id: string;
  template_name: CustomizedTemplateName;
  change_note?: string;
}): Promise<CustomizedResumeDetailResponse> {
  return apiRequest<CustomizedResumeDetailResponse>("/api/v1/customized-resumes/generate", {
    method: "POST",
    body: payload,
  });
}

export function regenerateCustomizedSection(
  resumeId: string,
  payload: {
    section: RegeneratableSection;
    instructions?: string;
  },
): Promise<CustomizedResumeDetailResponse> {
  return apiRequest<CustomizedResumeDetailResponse>(
    `/api/v1/customized-resumes/${encodeURIComponent(resumeId)}/regenerate-section`,
    {
      method: "POST",
      body: payload,
    },
  );
}

export function saveCustomizedResumeEdits(
  resumeId: string,
  payload: {
    structured_data: StructuredResumeData;
    section_order: string[];
    template_name: CustomizedTemplateName;
    change_note?: string;
  },
): Promise<CustomizedResumeDetailResponse> {
  return apiRequest<CustomizedResumeDetailResponse>(
    `/api/v1/customized-resumes/${encodeURIComponent(resumeId)}`,
    {
      method: "PUT",
      body: payload,
    },
  );
}

export function restoreCustomizedVersion(
  resumeId: string,
  versionId: string,
): Promise<CustomizedResumeDetailResponse> {
  return apiRequest<CustomizedResumeDetailResponse>(
    `/api/v1/customized-resumes/${encodeURIComponent(resumeId)}/versions/${encodeURIComponent(versionId)}/restore`,
    {
      method: "POST",
    },
  );
}

export function getCustomizedDownloadUrl(
  versionId: string,
  format: "pdf" | "docx",
): string {
  return `${getApiBaseUrl()}/api/v1/customized-resumes/versions/${encodeURIComponent(versionId)}/download?format=${format}`;
}
