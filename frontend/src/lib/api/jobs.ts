import { apiRequest } from "@/lib/api/client";

export interface JobSourceReference {
  id: string;
  job_source_id: string | null;
  source_name: string;
  source_type: string;
  external_job_id: string | null;
  original_url: string;
  raw_title: string;
  first_seen_at: string;
  last_seen_at: string;
}

export interface DiscoveredJob {
  id: string;
  title: string;
  company_name: string;
  description: string;
  required_skills: string[];
  educational_qualifications: string | null;
  experience_requirements: string | null;
  employment_type: string | null;
  location: string | null;
  salary: string | null;
  application_deadline: string | null;
  application_url: string;
  primary_source_name: string;
  discovered_at: string;
  last_seen_at: string;
  source_references: JobSourceReference[];
}

export interface JobListResponse {
  items: DiscoveredJob[];
  total: number;
  page: number;
  page_size: number;
  available_sources: string[];
  available_employment_types: string[];
}

export interface JobScanLog {
  id: string;
  job_source_id: string | null;
  source_name: string;
  source_type: string;
  status: string;
  retry_count: number;
  jobs_found: number;
  jobs_created: number;
  jobs_consolidated: number;
  error_message: string | null;
  started_at: string;
  finished_at: string;
}

export interface JobScanTriggerResponse {
  execution_mode: "sync" | "celery";
  queued_count: number;
  logs: JobScanLog[];
}

export interface JobQueryParams {
  q?: string;
  source_name?: string;
  employment_type?: string;
  location?: string;
  sort_by?: "discovered_at" | "title" | "company_name";
  sort_order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

export async function fetchDiscoveredJobs(params: JobQueryParams = {}): Promise<JobListResponse> {
  const search = new URLSearchParams();
  if (params.q?.trim()) search.set("q", params.q.trim());
  if (params.source_name?.trim()) search.set("source_name", params.source_name.trim());
  if (params.employment_type?.trim()) search.set("employment_type", params.employment_type.trim());
  if (params.location?.trim()) search.set("location", params.location.trim());
  if (params.sort_by) search.set("sort_by", params.sort_by);
  if (params.sort_order) search.set("sort_order", params.sort_order);
  if (params.page) search.set("page", String(params.page));
  if (params.page_size) search.set("page_size", String(params.page_size));

  const qs = search.toString();
  return apiRequest<JobListResponse>(`/api/v1/jobs${qs ? `?${qs}` : ""}`, {
    method: "GET",
    cache: "no-store",
  });
}

export async function triggerJobDiscoveryScan(
  mode: "sync" | "celery" | "auto" = "sync"
): Promise<JobScanTriggerResponse> {
  return apiRequest<JobScanTriggerResponse>("/api/v1/jobs/scan", {
    method: "POST",
    body: { mode },
    timeoutMs: 30000,
  });
}

export async function fetchJobScanLogs(): Promise<JobScanLog[]> {
  return apiRequest<JobScanLog[]>("/api/v1/jobs/scans/logs", {
    method: "GET",
    cache: "no-store",
  });
}
