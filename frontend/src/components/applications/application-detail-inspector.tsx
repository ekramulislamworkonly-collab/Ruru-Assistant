"use client";

import * as React from "react";
import {
  CheckCircle2,
  Clock,
  Download,
  ExternalLink,
  FileText,
  History,
  Save,
  Sparkles,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import { Textarea } from "@/components/ui/textarea";
import {
  fetchApplicationActivityLogs,
  getApplicationExactResumeDownloadUrl,
  updateApplicationNotes,
  updateApplicationStatus,
  type ApplicationActivityLog,
  type ApplicationStatus,
  type JobApplicationRecord,
  type TrackingStatus,
} from "@/lib/api/applications";
import { ApiError } from "@/lib/api/client";
import { getCoverLetterDownloadUrl } from "@/lib/api/cover-letters";

export const TRACKING_STATUS_OPTIONS: TrackingStatus[] = [
  "Awaiting Approval",
  "Ready to Apply",
  "Submitted",
  "Under Review",
  "Interview Scheduled",
  "Rejected",
  "Withdrawn",
  "Failed",
];

interface ApplicationDetailInspectorProps {
  application: JobApplicationRecord;
  onUpdated: (updated: JobApplicationRecord, message: string) => void;
  onError: (message: string) => void;
}

export function badgeVariantForStatus(
  status: ApplicationStatus,
): "default" | "secondary" | "outline" | "success" | "warning" | "destructive" {
  switch (status) {
    case "Submitted":
    case "Interview Scheduled":
      return "success";
    case "Under Review":
    case "Ready to Apply":
    case "Resume Generated":
      return "default";
    case "Awaiting Approval":
    case "Confirmation Pending":
      return "warning";
    case "Failed":
    case "Rejected":
      return "destructive";
    case "Withdrawn":
    case "Analyzed":
      return "secondary";
    default:
      return "outline";
  }
}

export function ApplicationDetailInspector({
  application,
  onUpdated,
  onError,
}: ApplicationDetailInspectorProps) {
  const [notes, setNotes] = React.useState(application.notes ?? "");
  const [nextStatus, setNextStatus] = React.useState<TrackingStatus>(
    (TRACKING_STATUS_OPTIONS.includes(application.status as TrackingStatus)
      ? application.status
      : "Submitted") as TrackingStatus,
  );
  const [statusNote, setStatusNote] = React.useState("");
  const [activityLogs, setActivityLogs] = React.useState<ApplicationActivityLog[]>([]);
  const [savingNotes, setSavingNotes] = React.useState(false);
  const [savingStatus, setSavingStatus] = React.useState(false);

  const loadLogs = React.useCallback(() => {
    fetchApplicationActivityLogs(application.id)
      .then((rows) => setActivityLogs(rows))
      .catch(() => {
        /* non-fatal */
      });
  }, [application.id]);

  React.useEffect(() => {
    let cancelled = false;
    fetchApplicationActivityLogs(application.id)
      .then((rows) => {
        if (!cancelled) setActivityLogs(rows);
      })
      .catch(() => {
        /* non-fatal */
      });
    return () => {
      cancelled = true;
    };
  }, [application.id]);

  async function handleSaveNotes(e: React.FormEvent) {
    e.preventDefault();
    setSavingNotes(true);
    try {
      const updated = await updateApplicationNotes(application.id, notes);
      loadLogs();
      onUpdated(updated, "Saved application notes and logged activity.");
    } catch (err) {
      onError(err instanceof ApiError ? err.message : "Failed to save notes.");
    } finally {
      setSavingNotes(false);
    }
  }

  async function handleSaveStatus() {
    setSavingStatus(true);
    try {
      const updated = await updateApplicationStatus(application.id, {
        status: nextStatus,
        note: statusNote.trim() || undefined,
      });
      setStatusNote("");
      loadLogs();
      onUpdated(updated, `Updated status to ${updated.status}.`);
    } catch (err) {
      onError(err instanceof ApiError ? err.message : "Failed to update status.");
    } finally {
      setSavingStatus(false);
    }
  }

  return (
    <Card>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <CardTitle className="text-lg">
              {application.job.title} — {application.job.company_name}
            </CardTitle>
            <CardDescription className="mt-1 flex flex-wrap items-center gap-2">
              <Badge variant={badgeVariantForStatus(application.status)}>{application.status}</Badge>
              <Badge variant="outline">{application.job.primary_source_name}</Badge>
              {application.match_score !== null && application.match_score !== undefined ? (
                <Badge variant="secondary">
                  <Sparkles className="mr-1 h-3 w-3" />
                  Match: {application.match_score}%
                </Badge>
              ) : null}
              {application.confirmation_id ? (
                <Badge variant="success">Ref: {application.confirmation_id}</Badge>
              ) : null}
            </CardDescription>
          </div>

          <Button asChild size="sm">
            <a href={application.job.application_url} target="_blank" rel="noreferrer">
              <ExternalLink className="h-3.5 w-3.5" />
              <span>Open Original Listing</span>
            </a>
          </Button>
        </div>
      </CardHeader>

      <Separator />

      <CardContent className="space-y-6 pt-5">
        {/* Metadata Grid */}
        <div className="grid gap-3 text-xs sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-lg border border-border p-3">
            <p className="font-medium text-muted-foreground">Application Date</p>
            <p className="mt-1 font-semibold text-foreground">
              {application.submitted_at
                ? new Date(application.submitted_at).toLocaleString()
                : "Not submitted yet"}
            </p>
          </div>
          <div className="rounded-lg border border-border p-3">
            <p className="font-medium text-muted-foreground">Last Updated</p>
            <p className="mt-1 font-semibold text-foreground">
              {new Date(application.updated_at).toLocaleString()}
            </p>
          </div>
          <div className="rounded-lg border border-border p-3">
            <p className="font-medium text-muted-foreground">Reference Number</p>
            <p className="mt-1 font-mono font-semibold text-foreground">
              {application.confirmation_id || "—"}
            </p>
          </div>
          <div className="rounded-lg border border-border p-3">
            <p className="font-medium text-muted-foreground">Submission Confirmation</p>
            <p className="mt-1 text-foreground">
              {application.confirmation_message || application.last_error || "Pending / Draft"}
            </p>
          </div>
        </div>

        {/* Exact Attached Documents */}
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-border bg-muted/20 p-3">
          <span className="mr-2 flex items-center gap-1.5 text-xs font-semibold text-foreground">
            <FileText className="h-4 w-4 text-primary" />
            <span>Exact Documents Used:</span>
          </span>
          {application.customized_resume_version_id ? (
            <>
              <Button asChild variant="outline" size="sm">
                <a href={getApplicationExactResumeDownloadUrl(application.id, "pdf")}>
                  <Download className="h-3.5 w-3.5" />
                  <span>
                    Resume v{application.customized_resume_version_number ?? "?"} (PDF)
                  </span>
                </a>
              </Button>
              <Button asChild variant="outline" size="sm">
                <a href={getApplicationExactResumeDownloadUrl(application.id, "docx")}>
                  <Download className="h-3.5 w-3.5" />
                  <span>
                    Resume v{application.customized_resume_version_number ?? "?"} (DOCX)
                  </span>
                </a>
              </Button>
            </>
          ) : (
            <Badge variant="outline">No customized resume attached</Badge>
          )}

          {application.cover_letter_version_id ? (
            <Button asChild variant="outline" size="sm">
              <a href={getCoverLetterDownloadUrl(application.cover_letter_version_id, "pdf")}>
                <Download className="h-3.5 w-3.5" />
                <span>
                  Cover Letter v{application.cover_letter_version_number ?? "?"} (PDF)
                </span>
              </a>
            </Button>
          ) : (
            <Badge variant="outline">No cover letter attached</Badge>
          )}
        </div>

        {/* Job Description Snapshot */}
        {application.job.description ? (
          <div className="space-y-1.5">
            <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Stored Job Description
            </p>
            <div className="max-h-40 overflow-y-auto whitespace-pre-line rounded-lg border border-border bg-muted/10 p-3 text-xs leading-relaxed text-foreground/90">
              {application.job.description}
            </div>
          </div>
        ) : null}

        {/* Manual Status Update & Notes */}
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="space-y-3 rounded-lg border border-border p-4">
            <p className="text-sm font-semibold text-foreground">Manual Status Update</p>
            <div className="space-y-2">
              <Label htmlFor={`status-select-${application.id}`}>Tracking Status</Label>
              <select
                id={`status-select-${application.id}`}
                value={nextStatus}
                onChange={(e) => setNextStatus(e.target.value as TrackingStatus)}
                className="flex h-9 w-full rounded-md border border-input bg-background px-2.5 text-sm"
              >
                {TRACKING_STATUS_OPTIONS.map((st) => (
                  <option key={st} value={st}>
                    {st}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-2">
              <Label htmlFor={`status-note-${application.id}`}>Activity Note (optional)</Label>
              <Input
                id={`status-note-${application.id}`}
                value={statusNote}
                onChange={(e) => setStatusNote(e.target.value)}
                placeholder="e.g., Recruiter screen scheduled for Friday"
              />
            </div>
            <Button type="button" size="sm" disabled={savingStatus} onClick={handleSaveStatus}>
              <CheckCircle2 className="h-3.5 w-3.5" />
              <span>{savingStatus ? "Updating..." : "Update Status"}</span>
            </Button>
          </div>

          <form onSubmit={handleSaveNotes} className="space-y-3 rounded-lg border border-border p-4">
            <Label htmlFor={`notes-area-${application.id}`} className="text-sm font-semibold">
              Application Notes
            </Label>
            <Textarea
              id={`notes-area-${application.id}`}
              rows={5}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Track recruiter contacts, interview topics, compensation notes, or follow-up dates..."
            />
            <Button type="submit" size="sm" variant="outline" disabled={savingNotes}>
              <Save className="h-3.5 w-3.5" />
              <span>{savingNotes ? "Saving..." : "Save Notes"}</span>
            </Button>
          </form>
        </div>

        {/* Chronological Activity History */}
        <div className="space-y-2">
          <h4 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            <History className="h-4 w-4 text-primary" />
            <span>Application Activity History ({activityLogs.length})</span>
          </h4>
          {activityLogs.length === 0 ? (
            <p className="text-xs text-muted-foreground">No recorded activity events yet.</p>
          ) : (
            <div className="space-y-2 rounded-lg border border-border p-3 text-xs">
              {activityLogs.map((log) => (
                <div
                  key={log.id}
                  className="flex flex-wrap items-start justify-between gap-2 border-b border-border/50 pb-2 last:border-0 last:pb-0"
                >
                  <div className="space-y-0.5">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge variant="outline" className="text-[10px]">
                        {log.event_type}
                      </Badge>
                      {log.to_status ? (
                        <Badge variant={badgeVariantForStatus(log.to_status as ApplicationStatus)} className="text-[10px]">
                          {log.to_status}
                        </Badge>
                      ) : null}
                    </div>
                    <p className="text-foreground/90">{log.message}</p>
                  </div>
                  <span className="flex shrink-0 items-center gap-1 font-mono text-[10px] text-muted-foreground">
                    <Clock className="h-3 w-3" />
                    {new Date(log.created_at).toLocaleString()}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
