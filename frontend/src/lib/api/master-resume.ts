import { apiRequest, getApiBaseUrl } from "@/lib/api/client";

export interface PersonalInformation {
  full_name: string | null;
  email: string | null;
  phone_number: string | null;
  location: string | null;
  linkedin_url: string | null;
  github_url: string | null;
  portfolio_url: string | null;
}

export interface EducationItem {
  id: string;
  institution: string;
  degree: string | null;
  field_of_study: string | null;
  start_date: string | null;
  end_date: string | null;
  gpa: string | null;
  location: string | null;
  highlights: string[];
}

export interface ExperienceItem {
  id: string;
  company: string;
  title: string;
  location: string | null;
  start_date: string | null;
  end_date: string | null;
  is_current: boolean;
  description: string | null;
  highlights: string[];
}

export interface ProjectItem {
  id: string;
  name: string;
  role: string | null;
  tech_stack: string[];
  url: string | null;
  start_date: string | null;
  end_date: string | null;
  description: string | null;
  highlights: string[];
}

export interface CertificationItem {
  id: string;
  name: string;
  issuer: string | null;
  issue_date: string | null;
  expiration_date: string | null;
  credential_id: string | null;
  credential_url: string | null;
}

export interface AchievementItem {
  id: string;
  title: string;
  description: string | null;
  date: string | null;
}

export interface VerificationFlag {
  id: string;
  section: string;
  field: string | null;
  severity: "warning" | "info";
  message: string;
  resolved: boolean;
}

export interface StructuredResumeData {
  personal_information: PersonalInformation;
  professional_summary: string | null;
  education: EducationItem[];
  technical_skills: string[];
  programming_languages: string[];
  frameworks: string[];
  projects: ProjectItem[];
  internships: ExperienceItem[];
  work_experience: ExperienceItem[];
  certifications: CertificationItem[];
  achievements: AchievementItem[];
}

export interface MasterResumeVersionSummary {
  id: string;
  version_number: number;
  source_type: string;
  change_note: string | null;
  original_filename: string;
  file_format: string;
  file_size_bytes: number;
  parser_provider: string;
  is_active: boolean;
  created_at: string;
}

export interface MasterResumeVersionDetail extends MasterResumeVersionSummary {
  content_type: string;
  file_sha256: string;
  extracted_text: string;
  structured_data: StructuredResumeData;
  verification_flags: VerificationFlag[];
}

export interface MasterResumeStateResponse {
  has_master_resume: boolean;
  master_resume_id: string | null;
  active_version: MasterResumeVersionDetail | null;
  versions: MasterResumeVersionSummary[];
}

export async function fetchMasterResumeState(): Promise<MasterResumeStateResponse> {
  return apiRequest<MasterResumeStateResponse>("/api/v1/master-resume", {
    method: "GET",
    cache: "no-store",
  });
}

export async function uploadMasterResume(
  file: File,
  changeNote?: string
): Promise<MasterResumeStateResponse> {
  const formData = new FormData();
  formData.append("file", file);
  if (changeNote && changeNote.trim()) {
    formData.append("change_note", changeNote.trim());
  }

  return apiRequest<MasterResumeStateResponse>("/api/v1/master-resume/upload", {
    method: "POST",
    body: formData,
    timeoutMs: 35000,
  });
}

export async function saveMasterResumeEdits(payload: {
  structured_data: StructuredResumeData;
  verification_flags: VerificationFlag[];
  change_note?: string;
}): Promise<MasterResumeStateResponse> {
  return apiRequest<MasterResumeStateResponse>("/api/v1/master-resume", {
    method: "PUT",
    body: payload,
  });
}

export async function fetchMasterResumeVersion(
  versionId: string
): Promise<MasterResumeVersionDetail> {
  return apiRequest<MasterResumeVersionDetail>(
    `/api/v1/master-resume/versions/${versionId}`,
    {
      method: "GET",
      cache: "no-store",
    }
  );
}

export async function restoreMasterResumeVersion(
  versionId: string
): Promise<MasterResumeStateResponse> {
  return apiRequest<MasterResumeStateResponse>(
    `/api/v1/master-resume/versions/${versionId}/restore`,
    {
      method: "POST",
    }
  );
}

export function getMasterResumeDownloadUrl(versionId: string): string {
  return `${getApiBaseUrl()}/api/v1/master-resume/versions/${versionId}/download`;
}
