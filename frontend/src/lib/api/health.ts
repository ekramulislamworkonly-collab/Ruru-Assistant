import { apiRequest } from "@/lib/api/client";

export interface DependencyStatus {
  status: "up" | "down" | "configured";
  detail?: string | null;
}

export interface HealthCheckResponse {
  status: "ok" | "degraded";
  service: string;
  version: string;
  environment: string;
  timestamp: string;
  dependencies: {
    database: DependencyStatus;
    redis: DependencyStatus;
    [key: string]: DependencyStatus;
  };
}

export async function fetchBackendHealth(): Promise<HealthCheckResponse> {
  return apiRequest<HealthCheckResponse>("/api/v1/health", {
    method: "GET",
    cache: "no-store",
    acceptedStatuses: [503],
  });
}
