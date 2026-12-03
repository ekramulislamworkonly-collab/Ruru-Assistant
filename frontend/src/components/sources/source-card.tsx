"use client";

import * as React from "react";
import {
  AlertTriangle,
  Building2,
  Clock,
  ExternalLink,
  Globe,
  Pencil,
  PlugZap,
  Power,
  Rss,
  Send,
  Shapes,
  Trash2,
} from "lucide-react";

import { StatusBadge } from "@/components/shared/status-badge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import type { ConnectionStatus, JobSource, SourceType } from "@/lib/api/job-sources";

interface SourceCardProps {
  source: JobSource;
  testing: boolean;
  toggling: boolean;
  deleting: boolean;
  onTest: (sourceId: string) => void;
  onToggle: (sourceId: string, nextEnabled: boolean) => void;
  onEdit: (source: JobSource) => void;
  onDelete: (sourceId: string) => void;
}

const TYPE_META: Record<
  SourceType,
  { label: string; icon: React.ComponentType<{ className?: string }> }
> = {
  job_website: { label: "Job Website", icon: Globe },
  company_career_page: { label: "Company Career Page", icon: Building2 },
  telegram: { label: "Telegram", icon: Send },
  rss_feed: { label: "RSS Feed", icon: Rss },
  other: { label: "Other", icon: Shapes },
};

function renderConnectionBadge(status: ConnectionStatus) {
  switch (status) {
    case "connected":
      return <StatusBadge status="up" label="Connected" />;
    case "error":
      return <StatusBadge status="down" label="Error" />;
    case "blocked":
      return <StatusBadge status="degraded" label="Restricted / Blocked" />;
    case "disabled":
      return <Badge variant="secondary">Disabled</Badge>;
    case "untested":
    default:
      return <Badge variant="outline">Untested</Badge>;
  }
}

function formatInterval(minutes: number): string {
  if (minutes < 60) return `Every ${minutes} min`;
  if (minutes % 60 === 0) {
    const hours = minutes / 60;
    return hours === 1 ? "Every 1 hour" : `Every ${hours} hours`;
  }
  return `Every ${minutes} min`;
}

export function SourceCard({
  source,
  testing,
  toggling,
  deleting,
  onTest,
  onToggle,
  onEdit,
  onDelete,
}: SourceCardProps) {
  const [confirmDelete, setConfirmDelete] = React.useState(false);
  const typeInfo = TYPE_META[source.source_type] ?? TYPE_META.other;
  const TypeIcon = typeInfo.icon;

  return (
    <Card className={!source.is_enabled ? "opacity-80" : undefined}>
      <CardContent className="space-y-4 p-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <div className="flex h-7 w-7 items-center justify-center rounded-md bg-muted text-primary">
                <TypeIcon className="h-4 w-4" />
              </div>
              <h3 className="text-base font-semibold text-foreground">{source.name}</h3>
              <Badge variant="secondary">{typeInfo.label}</Badge>
              {renderConnectionBadge(source.connection_status)}
            </div>

            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
              <a
                href={source.url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 font-mono text-primary hover:underline"
              >
                <span className="max-w-[360px] truncate">{source.url}</span>
                <ExternalLink className="h-3 w-3 shrink-0" />
              </a>

              <span className="inline-flex items-center gap-1">
                <Clock className="h-3 w-3" />
                {formatInterval(source.monitoring_interval_minutes)}
              </span>

              {source.source_type === "telegram" ? (
                <span>
                  Bot Token:{" "}
                  {source.has_telegram_bot_token
                    ? source.telegram_bot_token_masked
                    : "Not configured"}
                </span>
              ) : null}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={testing}
              onClick={() => onTest(source.id)}
            >
              <PlugZap className="h-3.5 w-3.5" />
              <span>{testing ? "Testing..." : "Test Connection"}</span>
            </Button>

            <Button
              type="button"
              variant={source.is_enabled ? "secondary" : "outline"}
              size="sm"
              disabled={toggling}
              onClick={() => onToggle(source.id, !source.is_enabled)}
            >
              <Power className="h-3.5 w-3.5" />
              <span>{source.is_enabled ? "Disable" : "Enable"}</span>
            </Button>

            <Button type="button" variant="ghost" size="sm" onClick={() => onEdit(source)}>
              <Pencil className="h-3.5 w-3.5" />
              <span>Edit</span>
            </Button>

            {confirmDelete ? (
              <div className="inline-flex items-center gap-1">
                <Button
                  type="button"
                  variant="destructive"
                  size="sm"
                  disabled={deleting}
                  onClick={() => onDelete(source.id)}
                >
                  {deleting ? "Removing..." : "Confirm"}
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => setConfirmDelete(false)}
                >
                  Cancel
                </Button>
              </div>
            ) : (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => setConfirmDelete(true)}
                className="text-destructive hover:text-destructive"
              >
                <Trash2 className="h-3.5 w-3.5" />
                <span>Remove</span>
              </Button>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-x-6 gap-y-1 border-t border-border pt-3 text-xs text-muted-foreground">
          <span>
            Last Successful Scan:{" "}
            <strong className="font-medium text-foreground">
              {source.last_successful_scan_at
                ? new Date(source.last_successful_scan_at).toLocaleString()
                : "Never"}
            </strong>
          </span>
          <span>
            Last Tested:{" "}
            <strong className="font-medium text-foreground">
              {source.last_tested_at ? new Date(source.last_tested_at).toLocaleString() : "Never"}
            </strong>
          </span>
        </div>

        {source.last_error ? (
          <Alert variant="destructive">
            <AlertTriangle className="h-4 w-4" />
            <AlertTitle>Last Error</AlertTitle>
            <AlertDescription>{source.last_error}</AlertDescription>
          </Alert>
        ) : null}
      </CardContent>
    </Card>
  );
}
