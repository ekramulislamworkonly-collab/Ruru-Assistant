import { apiRequest } from "@/lib/api/client";

export type SourceType =
  | "job_website"
  | "company_career_page"
  | "telegram"
  | "rss_feed"
  | "other";

export type ConnectionStatus = "untested" | "connected" | "error" | "blocked" | "disabled";

export interface AdapterMetadata {
  source_type: SourceType;
  display_name: string;
  description: string;
  preferred_methods: string[];
  setup_instructions: string[];
  requires_bot_token: boolean;
}

export interface JobSource {
  id: string;
  name: string;
  url: string;
  source_type: SourceType;
  monitoring_interval_minutes: number;
  is_enabled: boolean;
  connection_status: ConnectionStatus;
  last_tested_at: string | null;
  last_successful_scan_at: string | null;
  last_error: string | null;
  config: Record<string, unknown>;
  has_telegram_bot_token: boolean;
  telegram_bot_token_masked: string | null;
  created_at: string;
  updated_at: string;
}

export interface JobSourceCreatePayload {
  name: string;
  url: string;
  source_type: SourceType;
  monitoring_interval_minutes: number;
  is_enabled: boolean;
  config?: Record<string, unknown>;
  telegram_bot_token?: string | null;
}

export interface JobSourceUpdatePayload {
  name?: string;
  url?: string;
  source_type?: SourceType;
  monitoring_interval_minutes?: number;
  is_enabled?: boolean;
  config?: Record<string, unknown>;
  telegram_bot_token?: string | null;
  clear_telegram_bot_token?: boolean;
}

export interface SourceTestResult {
  ok: boolean;
  status: string;
  message: string;
  http_status: number | null;
  detected_format: string | null;
  details: Record<string, unknown>;
}

export interface JobSourceTestResponse {
  source: JobSource;
  test_result: SourceTestResult;
}

export async function fetchSourceAdapters(): Promise<AdapterMetadata[]> {
  return apiRequest<AdapterMetadata[]>("/api/v1/job-sources/adapters", {
    method: "GET",
    cache: "no-store",
  });
}

export async function fetchJobSources(sourceType?: SourceType | "all"): Promise<JobSource[]> {
  const query = sourceType && sourceType !== "all" ? `?source_type=${encodeURIComponent(sourceType)}` : "";
  return apiRequest<JobSource[]>(`/api/v1/job-sources${query}`, {
    method: "GET",
    cache: "no-store",
  });
}

export async function createJobSource(payload: JobSourceCreatePayload): Promise<JobSource> {
  return apiRequest<JobSource>("/api/v1/job-sources", {
    method: "POST",
    body: payload,
  });
}

export async function updateJobSource(
  sourceId: string,
  payload: JobSourceUpdatePayload
): Promise<JobSource> {
  return apiRequest<JobSource>(`/api/v1/job-sources/${sourceId}`, {
    method: "PATCH",
    body: payload,
  });
}

export async function toggleJobSource(sourceId: string, isEnabled: boolean): Promise<JobSource> {
  return apiRequest<JobSource>(`/api/v1/job-sources/${sourceId}/toggle`, {
    method: "POST",
    body: { is_enabled: isEnabled },
  });
}

export async function testJobSource(sourceId: string): Promise<JobSourceTestResponse> {
  return apiRequest<JobSourceTestResponse>(`/api/v1/job-sources/${sourceId}/test`, {
    method: "POST",
    timeoutMs: 15000,
  });
}

export async function deleteJobSource(sourceId: string): Promise<{ message: string }> {
  return apiRequest<{ message: string }>(`/api/v1/job-sources/${sourceId}`, {
    method: "DELETE",
  });
}
