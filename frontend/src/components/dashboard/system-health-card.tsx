"use client";

import * as React from "react";
import { Database, RefreshCw, Server, Layers } from "lucide-react";

import { StatusBadge } from "@/components/shared/status-badge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, getApiBaseUrl } from "@/lib/api/client";
import { fetchBackendHealth, type HealthCheckResponse } from "@/lib/api/health";

export function SystemHealthCard() {
  const [health, setHealth] = React.useState<HealthCheckResponse | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [loading, setLoading] = React.useState<boolean>(true);
  const [refreshing, setRefreshing] = React.useState<boolean>(false);

  const applyHealthSuccess = (result: HealthCheckResponse) => {
    setHealth(result);
    setError(null);
  };

  const applyHealthError = (err: unknown) => {
    setHealth(null);
    if (err instanceof ApiError) {
      setError(err.message);
    } else {
      setError("Failed to fetch backend health status.");
    }
  };

  React.useEffect(() => {
    let active = true;

    fetchBackendHealth()
      .then((result) => {
        if (!active) return;
        applyHealthSuccess(result);
      })
      .catch((err) => {
        if (!active) return;
        applyHealthError(err);
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, []);

  const handleRefresh = async () => {
    setRefreshing(true);
    setError(null);
    try {
      const result = await fetchBackendHealth();
      applyHealthSuccess(result);
    } catch (err) {
      applyHealthError(err);
    } finally {
      setRefreshing(false);
    }
  };

  const apiBaseUrl = getApiBaseUrl();

  return (
    <Card>
      <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <CardTitle>System &amp; Backend Connectivity</CardTitle>
          <CardDescription>
            Live health telemetry from <code className="font-mono text-xs">{apiBaseUrl}/api/v1/health</code>
          </CardDescription>
        </div>

        <div className="flex items-center gap-2.5">
          {loading ? (
            <StatusBadge status="loading" />
          ) : error ? (
            <StatusBadge status="down" label="Backend Offline" />
          ) : health ? (
            <StatusBadge
              status={health.status === "ok" ? "ok" : "degraded"}
              label={health.status === "ok" ? "All Systems Operational" : "Degraded"}
            />
          ) : null}

          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void handleRefresh()}
            disabled={loading || refreshing}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
            <span>Refresh</span>
          </Button>
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {loading ? (
          <div className="grid gap-4 sm:grid-cols-3">
            <Skeleton className="h-24 rounded-lg" />
            <Skeleton className="h-24 rounded-lg" />
            <Skeleton className="h-24 rounded-lg" />
          </div>
        ) : error ? (
          <Alert variant="destructive">
            <Server className="h-4 w-4" />
            <AlertTitle>Backend API unreachable</AlertTitle>
            <AlertDescription>
              {error} Ensure the FastAPI server is running on{" "}
              <code className="font-mono">{apiBaseUrl}</code> and CORS allows this origin.
            </AlertDescription>
          </Alert>
        ) : health ? (
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="rounded-lg border border-border bg-muted/30 p-4">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
                  <Server className="h-3.5 w-3.5 text-primary" />
                  FastAPI Service
                </span>
                <StatusBadge status="up" label="Online" />
              </div>
              <p className="mt-2.5 text-sm font-semibold text-foreground">
                {health.service} v{health.version}
              </p>
              <p className="mt-0.5 text-xs text-muted-foreground">
                Environment: {health.environment}
              </p>
            </div>

            <div className="rounded-lg border border-border bg-muted/30 p-4">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
                  <Database className="h-3.5 w-3.5 text-primary" />
                  PostgreSQL
                </span>
                <StatusBadge
                  status={health.dependencies.database?.status === "up" ? "up" : "down"}
                />
              </div>
              <p className="mt-2.5 text-sm font-semibold text-foreground">
                {health.dependencies.database?.status === "up"
                  ? "SQLAlchemy Pool Ready"
                  : "Connection Error"}
              </p>
              <p className="mt-0.5 text-xs text-muted-foreground">
                {health.dependencies.database?.detail ?? "Database status reported by backend"}
              </p>
            </div>

            <div className="rounded-lg border border-border bg-muted/30 p-4">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
                  <Layers className="h-3.5 w-3.5 text-primary" />
                  Redis / Queue
                </span>
                <StatusBadge status="configured" label="Standby" />
              </div>
              <p className="mt-2.5 text-sm font-semibold text-foreground">Celery Broker Ready</p>
              <p className="mt-0.5 text-xs text-muted-foreground">
                {health.dependencies.redis?.detail ?? "Configured for upcoming worker phase"}
              </p>
            </div>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
