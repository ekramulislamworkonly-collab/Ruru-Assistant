"use client";

import { Activity, AlertTriangle, CheckCircle2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { JobScanLog } from "@/lib/api/jobs";

interface ScanLogsPanelProps {
  logs: JobScanLog[];
}

export function ScanLogsPanel({ logs }: ScanLogsPanelProps) {
  return (
    <Card>
      <CardHeader>
        <div className="flex items-center gap-2">
          <Activity className="h-4 w-4 text-primary" />
          <CardTitle className="text-sm">Recent Source Scan Logs</CardTitle>
        </div>
        <CardDescription>
          Isolated per-source scan execution history, retries, consolidation counts, and errors.
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-2.5">
        {logs.length === 0 ? (
          <p className="text-xs text-muted-foreground">No scans have been executed yet.</p>
        ) : (
          logs.map((log) => (
            <div
              key={log.id}
              className="flex flex-col gap-2 rounded-lg border border-border p-3 text-xs sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  {log.status === "success" ? (
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />
                  ) : (
                    <AlertTriangle className="h-3.5 w-3.5 text-amber-500" />
                  )}
                  <span className="font-semibold text-foreground">{log.source_name}</span>
                  <Badge
                    variant={
                      log.status === "success"
                        ? "success"
                        : log.status === "blocked"
                          ? "warning"
                          : "destructive"
                    }
                  >
                    {log.status}
                  </Badge>
                  {log.retry_count > 0 ? (
                    <Badge variant="outline">Retries: {log.retry_count}</Badge>
                  ) : null}
                </div>
                {log.error_message ? (
                  <p className="text-destructive">{log.error_message}</p>
                ) : (
                  <p className="text-muted-foreground">
                    Found {log.jobs_found} · Added {log.jobs_created} · Consolidated{" "}
                    {log.jobs_consolidated}
                  </p>
                )}
              </div>

              <span className="shrink-0 text-muted-foreground">
                {new Date(log.finished_at).toLocaleString()}
              </span>
            </div>
          ))
        )}
      </CardContent>
    </Card>
  );
}
