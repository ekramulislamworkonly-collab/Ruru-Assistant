"use client";

import { Clock, Download, RotateCcw } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  getMasterResumeDownloadUrl,
  type MasterResumeVersionSummary,
} from "@/lib/api/master-resume";

interface ResumeVersionHistoryProps {
  versions: MasterResumeVersionSummary[];
  restoringId: string | null;
  onRestore: (versionId: string) => void;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function sourceBadgeLabel(sourceType: string): string {
  switch (sourceType) {
    case "upload":
      return "Uploaded";
    case "manual_edit":
      return "Edited";
    case "restore":
      return "Restored";
    default:
      return sourceType;
  }
}

export function ResumeVersionHistory({
  versions,
  restoringId,
  onRestore,
}: ResumeVersionHistoryProps) {
  return (
    <Card>
      <CardHeader>
        <div className="flex items-center gap-2">
          <Clock className="h-4 w-4 text-primary" />
          <CardTitle>Version History</CardTitle>
        </div>
        <CardDescription>
          Every uploaded document, manual edit, and restore is tracked. Original uploaded files
          remain preserved for download.
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-3">
        {versions.length === 0 ? (
          <p className="text-sm text-muted-foreground">No resume versions recorded yet.</p>
        ) : (
          versions.map((version) => (
            <div
              key={version.id}
              className="flex flex-col gap-3 rounded-lg border border-border bg-muted/20 p-4 sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-semibold text-foreground">
                    Version {version.version_number}
                  </span>
                  {version.is_active ? <Badge variant="success">Active</Badge> : null}
                  <Badge variant="secondary">{sourceBadgeLabel(version.source_type)}</Badge>
                  <Badge variant="outline" className="uppercase">
                    {version.file_format}
                  </Badge>
                </div>

                <p className="text-sm text-foreground/90">
                  {version.change_note || version.original_filename}
                </p>

                <p className="text-xs text-muted-foreground">
                  File: <span className="font-mono">{version.original_filename}</span> (
                  {formatBytes(version.file_size_bytes)}) · Parser: {version.parser_provider} ·{" "}
                  {new Date(version.created_at).toLocaleString()}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Button asChild variant="outline" size="sm">
                  <a href={getMasterResumeDownloadUrl(version.id)} download>
                    <Download className="h-3.5 w-3.5" />
                    <span>Download Original</span>
                  </a>
                </Button>

                {!version.is_active ? (
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    disabled={restoringId === version.id}
                    onClick={() => onRestore(version.id)}
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    <span>
                      {restoringId === version.id ? "Restoring..." : "Restore Version"}
                    </span>
                  </Button>
                ) : null}
              </div>
            </div>
          ))
        )}
      </CardContent>
    </Card>
  );
}
