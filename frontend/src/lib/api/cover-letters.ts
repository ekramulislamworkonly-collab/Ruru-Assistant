import { apiRequest, getApiBaseUrl } from "@/lib/api/client";

export type CoverLetterTone = "professional" | "enthusiastic" | "concise" | "technical";

export interface CoverLetterCandidateHeader {
  full_name: string;
  email: string | null;
  phone_number: string | null;
  location: string | null;
  linkedin_url: string | null;
  github_url: string | null;
  portfolio_url: string | null;
}

export interface CoverLetterJobInfo {
  id: string;
  title: string;
  company_name: string;
  location: string | null;
  employment_type: string | null;
  application_url: string;
}

export interface CoverLetterVersionSummary {
  id: string;
  cover_letter_id: string;
  job_id: string;
  master_resume_version_id: string;
  version_number: number;
  source_type: string;
  tone: CoverLetterTone;
  change_note: string | null;
  generation_provider: string;
  model_name: string;
  is_active: boolean;
  created_at: string;
}

export interface CoverLetterVersionDetail extends CoverLetterVersionSummary {
  subject_line: string;
  salutation: string;
  body_paragraphs: string[];
  closing: string;
  signature: string;
  highlighted_projects: string[];
  highlighted_experience: string[];
  safety_notes: string[];
}

export interface CoverLetterDetailResponse {
  has_cover_letter: boolean;
  cover_letter_id: string | null;
  master_resume_version_id: string | null;
  candidate: CoverLetterCandidateHeader;
  job: CoverLetterJobInfo;
  active_version: CoverLetterVersionDetail | null;
  versions: CoverLetterVersionSummary[];
}

export interface CoverLetterListItem {
  cover_letter_id: string;
  job: CoverLetterJobInfo;
  master_resume_version_id: string;
  active_version: CoverLetterVersionSummary;
}

export function fetchCoverLetters(): Promise<CoverLetterListItem[]> {
  return apiRequest<CoverLetterListItem[]>("/api/v1/cover-letters");
}

export function fetchCoverLetterByJob(jobId: string): Promise<CoverLetterDetailResponse> {
  return apiRequest<CoverLetterDetailResponse>(
    `/api/v1/cover-letters/by-job/${encodeURIComponent(jobId)}`,
  );
}

export function generateCoverLetterApi(payload: {
  job_id: string;
  tone: CoverLetterTone;
  instructions?: string;
}): Promise<CoverLetterDetailResponse> {
  return apiRequest<CoverLetterDetailResponse>("/api/v1/cover-letters/generate", {
    method: "POST",
    body: payload,
  });
}

export function regenerateCoverLetterApi(
  coverLetterId: string,
  payload: {
    tone: CoverLetterTone;
    instructions?: string;
  },
): Promise<CoverLetterDetailResponse> {
  return apiRequest<CoverLetterDetailResponse>(
    `/api/v1/cover-letters/${encodeURIComponent(coverLetterId)}/regenerate`,
    {
      method: "POST",
      body: payload,
    },
  );
}

export function saveCoverLetterEdits(
  coverLetterId: string,
  payload: {
    tone: CoverLetterTone;
    subject_line: string;
    salutation: string;
    body_paragraphs: string[];
    closing: string;
    signature: string;
    change_note?: string;
  },
): Promise<CoverLetterDetailResponse> {
  return apiRequest<CoverLetterDetailResponse>(
    `/api/v1/cover-letters/${encodeURIComponent(coverLetterId)}`,
    {
      method: "PUT",
      body: payload,
    },
  );
}

export function restoreCoverLetterVersion(
  coverLetterId: string,
  versionId: string,
): Promise<CoverLetterDetailResponse> {
  return apiRequest<CoverLetterDetailResponse>(
    `/api/v1/cover-letters/${encodeURIComponent(coverLetterId)}/versions/${encodeURIComponent(versionId)}/restore`,
    {
      method: "POST",
    },
  );
}

export function getCoverLetterDownloadUrl(
  versionId: string,
  format: "pdf" | "docx",
): string {
  return `${getApiBaseUrl()}/api/v1/cover-letters/versions/${encodeURIComponent(versionId)}/download?format=${format}`;
}
