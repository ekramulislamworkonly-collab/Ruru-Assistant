import { apiRequest } from "@/lib/api/client";

export interface SkillMatchBreakdown {
  matched_skills: string[];
  score: number;
  summary: string;
}

export interface QualificationMatchResult {
  status: "matched" | "partial" | "missing_or_unverified" | "not_required" | "mismatch";
  candidate_education: string[];
  required_education: string | null;
  summary: string;
}

export interface ExperienceMatchResult {
  status: "matched" | "partial" | "insufficient" | "missing_or_unverified" | "not_specified";
  candidate_experience_summary: string;
  required_experience: string | null;
  summary: string;
}

export interface RelevantProjectMatch {
  project_name: string;
  matched_technologies: string[];
  relevance_reason: string;
}

export interface JobMatchStructuredResult {
  overall_score: number;
  technical_skills_match: SkillMatchBreakdown;
  educational_qualification_match: QualificationMatchResult;
  experience_match: ExperienceMatchResult;
  relevant_projects: RelevantProjectMatch[];
  missing_required_skills: string[];
  preferred_skills_possessed: string[];
  eligibility_concerns: string[];
  score_explanation: string;
}

export interface MatchingPreferences {
  id: string;
  preferred_job_titles: string[];
  preferred_industries: string[];
  preferred_locations: string[];
  remote_jobs: boolean;
  entry_level_positions: boolean;
  internship_opportunities: boolean;
  minimum_match_score: number;
  maximum_experience_years: number | null;
  salary_preferences: string | null;
  excluded_companies: string[];
  updated_at: string;
}

export type MatchingPreferencesPayload = Omit<MatchingPreferences, "id" | "updated_at">;

export interface PreferenceEvaluationResult {
  matches_preferences: boolean;
  filter_reasons: string[];
}

export interface MatchedJobSummary {
  id: string;
  title: string;
  company_name: string;
  location: string | null;
  employment_type: string | null;
  salary: string | null;
  experience_requirements: string | null;
  educational_qualifications: string | null;
  application_url: string;
  primary_source_name: string;
  discovered_at: string;
}

export interface JobMatchAnalysis {
  id: string;
  job_id: string;
  master_resume_version_id: string;
  overall_score: number;
  analysis: JobMatchStructuredResult;
  analysis_provider: string;
  model_name: string;
  retry_count: number;
  preference_fit: PreferenceEvaluationResult;
  job: MatchedJobSummary;
  created_at: string;
  updated_at: string;
}

export interface RunMatchingResponse {
  master_resume_version_id: string;
  master_resume_version_number: number;
  analyzed_count: number;
  skipped_existing_count: number;
  failed_count: number;
  errors: string[];
  analyses: JobMatchAnalysis[];
}

export async function fetchMatchingPreferences(): Promise<MatchingPreferences> {
  return apiRequest<MatchingPreferences>("/api/v1/matching/preferences", {
    method: "GET",
    cache: "no-store",
  });
}

export async function updateMatchingPreferences(
  payload: MatchingPreferencesPayload
): Promise<MatchingPreferences> {
  return apiRequest<MatchingPreferences>("/api/v1/matching/preferences", {
    method: "PUT",
    body: payload,
  });
}

export async function fetchMatchAnalyses(options?: {
  applyPreferences?: boolean;
  sortBy?: "score_desc" | "score_asc" | "recent";
}): Promise<JobMatchAnalysis[]> {
  const qs = new URLSearchParams();
  if (options?.applyPreferences) qs.set("apply_preferences", "true");
  if (options?.sortBy) qs.set("sort_by", options.sortBy);
  const query = qs.toString();
  return apiRequest<JobMatchAnalysis[]>(`/api/v1/matching/analyses${query ? `?${query}` : ""}`, {
    method: "GET",
    cache: "no-store",
  });
}

export async function runJobMatching(forceReanalyze = false): Promise<RunMatchingResponse> {
  return apiRequest<RunMatchingResponse>("/api/v1/matching/run", {
    method: "POST",
    body: { force_reanalyze: forceReanalyze },
    timeoutMs: 60000,
  });
}

export async function analyzeSingleJob(
  jobId: string,
  forceReanalyze = true
): Promise<JobMatchAnalysis> {
  return apiRequest<JobMatchAnalysis>(
    `/api/v1/matching/jobs/${jobId}/analyze?force_reanalyze=${forceReanalyze ? "true" : "false"}`,
    {
      method: "POST",
      timeoutMs: 45000,
    }
  );
}
