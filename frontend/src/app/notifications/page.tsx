"use client";

import * as React from "react";
import {
  AlertCircle,
  Bell,
  CalendarClock,
  CheckCircle2,
  Mail,
  RefreshCw,
  Save,
  Send,
  Server,
} from "lucide-react";

import { EmptyState } from "@/components/shared/empty-state";
import { PageHeader } from "@/components/shared/page-header";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchApplications, type JobApplicationRecord } from "@/lib/api/applications";
import { ApiError } from "@/lib/api/client";
import {
  fetchNotificationHistory,
  fetchNotificationPreferences,
  saveNotificationPreferences,
  sendInterviewReminderApi,
  sendTestNotificationApi,
  triggerDailySummaryApi,
  type NotificationLogRecord,
  type NotificationPreferencePayload,
  type NotificationPreferenceResponse,
  type NotificationType,
} from "@/lib/api/notifications";

const CATEGORY_OPTIONS: Array<{
  key: NotificationType;
  label: string;
  description: string;
}> = [
  {
    key: "new_relevant_job",
    label: "New Relevant Job Discovered",
    description: "Alert when discovery finds new listings from your configured sources.",
  },
  {
    key: "job_matching_completed",
    label: "Job Matching Completed",
    description: "Send match score, company, and job URL after AI compatibility analysis.",
  },
  {
    key: "customized_resume_generated",
    label: "Customized Resume Generated",
    description: "Notify when a tailored ATS resume version is ready for download.",
  },
  {
    key: "application_awaiting_approval",
    label: "Application Awaiting Approval",
    description: "Prompt you to review prepared fields, unknown questions, and legal declarations.",
  },
  {
    key: "application_submitted",
    label: "Application Successfully Submitted",
    description: "Confirm submission with verified reference ID and timestamp.",
  },
  {
    key: "application_failed",
    label: "Application Submission Failed",
    description: "Immediate alert if verification fails or requires manual follow-up.",
  },
  {
    key: "interview_reminder",
    label: "Interview Reminder",
    description: "Reminder with job details and interview schedule notes.",
  },
  {
    key: "daily_discovery_summary",
    label: "Daily Job Discovery Summary",
    description: "Daily digest summarizing new jobs, match scores, and pending approvals.",
  },
];

function deliveryBadgeVariant(
  status: string,
): "success" | "destructive" | "warning" | "outline" {
  switch (status) {
    case "sent":
      return "success";
    case "failed":
      return "destructive";
    case "not_configured":
    case "skipped_disabled":
      return "warning";
    default:
      return "outline";
  }
}

export default function NotificationsPage() {
  const [prefs, setPrefs] = React.useState<NotificationPreferenceResponse | null>(null);
  const [draft, setDraft] = React.useState<NotificationPreferencePayload | null>(null);
  const [history, setHistory] = React.useState<NotificationLogRecord[]>([]);
  const [applications, setApplications] = React.useState<JobApplicationRecord[]>([]);
  const [selectedLog, setSelectedLog] = React.useState<NotificationLogRecord | null>(null);

  const [testType, setTestType] = React.useState<NotificationType>("new_relevant_job");
  const [testRecipient, setTestRecipient] = React.useState("");
  const [reminderAppId, setReminderAppId] = React.useState("");
  const [reminderDate, setReminderDate] = React.useState("Tomorrow at 10:00 AM");
  const [filterType, setFilterType] = React.useState("");
  const [filterStatus, setFilterStatus] = React.useState("");

  const [loading, setLoading] = React.useState(true);
  const [saving, setSaving] = React.useState(false);
  const [sendingTest, setSendingTest] = React.useState(false);
  const [sendingDigest, setSendingDigest] = React.useState(false);
  const [sendingReminder, setSendingReminder] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const loadAll = React.useCallback(
    async (nextType?: string, nextStatus?: string) => {
      const [prefRes, histRes, appRows] = await Promise.all([
        fetchNotificationPreferences(),
        fetchNotificationHistory({
          notification_type: nextType !== undefined ? nextType : filterType,
          delivery_status: nextStatus !== undefined ? nextStatus : filterStatus,
        }),
        fetchApplications().catch(() => [] as JobApplicationRecord[]),
      ]);
      setPrefs(prefRes);
      setDraft({
        email_enabled: prefRes.email_enabled,
        recipient_email: prefRes.recipient_email,
        new_relevant_job: prefRes.new_relevant_job,
        job_matching_completed: prefRes.job_matching_completed,
        customized_resume_generated: prefRes.customized_resume_generated,
        application_awaiting_approval: prefRes.application_awaiting_approval,
        application_submitted: prefRes.application_submitted,
        application_failed: prefRes.application_failed,
        interview_reminder: prefRes.interview_reminder,
        daily_discovery_summary: prefRes.daily_discovery_summary,
      });
      setHistory(histRes);
      setApplications(appRows);
      if (histRes.length > 0) {
        setSelectedLog((prev) =>
          prev && histRes.some((h) => h.id === prev.id) ? prev : histRes[0],
        );
      } else {
        setSelectedLog(null);
      }
      if (appRows.length > 0) {
        setReminderAppId((prev) => prev || appRows[0].id);
      }
    },
    [filterType, filterStatus],
  );

  React.useEffect(() => {
    let cancelled = false;
    Promise.all([
      fetchNotificationPreferences(),
      fetchNotificationHistory(),
      fetchApplications().catch(() => [] as JobApplicationRecord[]),
    ])
      .then(([prefRes, histRes, appRows]) => {
        if (cancelled) return;
        setPrefs(prefRes);
        setDraft({
          email_enabled: prefRes.email_enabled,
          recipient_email: prefRes.recipient_email,
          new_relevant_job: prefRes.new_relevant_job,
          job_matching_completed: prefRes.job_matching_completed,
          customized_resume_generated: prefRes.customized_resume_generated,
          application_awaiting_approval: prefRes.application_awaiting_approval,
          application_submitted: prefRes.application_submitted,
          application_failed: prefRes.application_failed,
          interview_reminder: prefRes.interview_reminder,
          daily_discovery_summary: prefRes.daily_discovery_summary,
        });
        setHistory(histRes);
        setApplications(appRows);
        if (histRes[0]) setSelectedLog(histRes[0]);
        if (appRows[0]) setReminderAppId(appRows[0].id);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : "Failed to load notifications.");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  async function handleSavePreferences(e: React.FormEvent) {
    e.preventDefault();
    if (!draft) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await saveNotificationPreferences({
        ...draft,
        recipient_email: draft.recipient_email?.trim() || null,
      });
      setPrefs(updated);
      setNotice("Saved email notification preferences.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save preferences.");
    } finally {
      setSaving(false);
    }
  }

  async function handleSendTest() {
    setSendingTest(true);
    setError(null);
    setNotice(null);
    try {
      const log = await sendTestNotificationApi({
        notification_type: testType,
        recipient_override: testRecipient.trim() || undefined,
      });
      await loadAll();
      setSelectedLog(log);
      setNotice(
        `Processed test notification (${log.notification_type}) -> status: ${log.delivery_status}.`,
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to send test notification.");
    } finally {
      setSendingTest(false);
    }
  }

  async function handleTriggerDailySummary() {
    setSendingDigest(true);
    setError(null);
    setNotice(null);
    try {
      const log = await triggerDailySummaryApi();
      await loadAll();
      setSelectedLog(log);
      setNotice(`Generated Daily Job Discovery Summary -> status: ${log.delivery_status}.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to trigger daily summary.");
    } finally {
      setSendingDigest(false);
    }
  }

  async function handleSendInterviewReminder() {
    if (!reminderAppId || !reminderDate.trim()) return;
    setSendingReminder(true);
    setError(null);
    setNotice(null);
    try {
      const log = await sendInterviewReminderApi({
        application_id: reminderAppId,
        interview_date: reminderDate.trim(),
      });
      await loadAll();
      setSelectedLog(log);
      setNotice(`Processed Interview Reminder -> status: ${log.delivery_status}.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to send interview reminder.");
    } finally {
      setSendingReminder(false);
    }
  }

  if (loading || !draft || !prefs) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-20 w-full rounded-xl" />
        <Skeleton className="h-96 w-full rounded-xl" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Email Notifications"
        description="Configure free SMTP alerts (Gmail App Password or local SMTP), manage category toggles, send daily summaries, and audit delivery history."
        badge={<Badge variant="secondary">Phase 11 · Free SMTP</Badge>}
        actions={
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={sendingDigest}
              onClick={handleTriggerDailySummary}
            >
              <Mail className="h-4 w-4" />
              <span>{sendingDigest ? "Building Digest..." : "Send Daily Summary"}</span>
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => loadAll()}
            >
              <RefreshCw className="h-4 w-4" />
              <span>Refresh</span>
            </Button>
          </div>
        }
      />

      {error ? (
        <Alert variant="destructive">
          <AlertCircle className="h-4 w-4" />
          <AlertTitle>Notification error</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}

      {notice ? (
        <Alert>
          <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          <AlertTitle>Processed</AlertTitle>
          <AlertDescription>{notice}</AlertDescription>
        </Alert>
      ) : null}

      {/* SMTP Configuration Status */}
      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-3 p-4 text-xs">
          <div className="flex items-center gap-2.5">
            <Server className="h-4 w-4 text-primary" />
            <div>
              <p className="font-semibold text-foreground">
                SMTP Transport:{" "}
                {prefs.smtp_configured
                  ? `Active (${prefs.smtp_host_preview})`
                  : "Not Configured in Environment (.env)"}
              </p>
              <p className="text-muted-foreground">
                Effective Recipient: <span className="font-mono">{prefs.effective_recipient}</span> ·
                Configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, and `SMTP_PASSWORD` in `.env` (100% free with Gmail App Password or local SMTP).
              </p>
            </div>
          </div>
          <Badge variant={prefs.smtp_configured ? "success" : "warning"}>
            {prefs.smtp_configured ? "SMTP Connected" : "Dry-Log Mode"}
          </Badge>
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left: Category Toggles & Preferences */}
        <form onSubmit={handleSavePreferences} className="space-y-4 lg:col-span-7">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Notification Preferences</CardTitle>
              <CardDescription>
                Enable or disable specific notification categories and choose a test/destination email.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="recipient-email">Recipient Email (optional override)</Label>
                  <Input
                    id="recipient-email"
                    type="email"
                    value={draft.recipient_email ?? ""}
                    onChange={(e) =>
                      setDraft({ ...draft, recipient_email: e.target.value || null })
                    }
                    placeholder={prefs.effective_recipient}
                  />
                </div>
                <div className="flex items-end">
                  <label className="flex h-10 w-full cursor-pointer items-center gap-2 rounded-md border border-border px-3 text-sm font-medium">
                    <input
                      type="checkbox"
                      checked={draft.email_enabled}
                      onChange={(e) =>
                        setDraft({ ...draft, email_enabled: e.target.checked })
                      }
                    />
                    <span>Master Email Delivery Enabled</span>
                  </label>
                </div>
              </div>

              <div className="grid gap-2.5 sm:grid-cols-2">
                {CATEGORY_OPTIONS.map((cat) => (
                  <label
                    key={cat.key}
                    className="flex cursor-pointer items-start gap-2.5 rounded-lg border border-border p-3 text-xs hover:bg-muted/30"
                  >
                    <input
                      type="checkbox"
                      checked={Boolean(draft[cat.key])}
                      onChange={(e) =>
                        setDraft({ ...draft, [cat.key]: e.target.checked })
                      }
                      className="mt-0.5"
                    />
                    <div>
                      <p className="font-semibold text-foreground">{cat.label}</p>
                      <p className="text-muted-foreground">{cat.description}</p>
                    </div>
                  </label>
                ))}
              </div>

              <Button type="submit" disabled={saving}>
                <Save className="h-4 w-4" />
                <span>{saving ? "Saving..." : "Save Notification Preferences"}</span>
              </Button>
            </CardContent>
          </Card>
        </form>

        {/* Right: Test Account Delivery & Interview Reminder */}
        <div className="space-y-4 lg:col-span-5">
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2 text-base">
                <Send className="h-4 w-4 text-primary" />
                <span>Test Email Delivery</span>
              </CardTitle>
              <CardDescription>
                Preview templates and verify delivery to your test account before deployment.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="space-y-1.5">
                <Label htmlFor="test-type-select">Notification Type</Label>
                <select
                  id="test-type-select"
                  value={testType}
                  onChange={(e) => setTestType(e.target.value as NotificationType)}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-2.5 text-sm"
                >
                  {CATEGORY_OPTIONS.map((cat) => (
                    <option key={cat.key} value={cat.key}>
                      {cat.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="test-recipient-input">Test Account Email (optional)</Label>
                <Input
                  id="test-recipient-input"
                  type="email"
                  value={testRecipient}
                  onChange={(e) => setTestRecipient(e.target.value)}
                  placeholder="test-inbox@example.com"
                />
              </div>
              <Button
                type="button"
                size="sm"
                disabled={sendingTest}
                onClick={handleSendTest}
                className="w-full"
              >
                <Send className="h-3.5 w-3.5" />
                <span>{sendingTest ? "Sending..." : "Send Test Notification"}</span>
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2 text-base">
                <CalendarClock className="h-4 w-4 text-primary" />
                <span>Send Interview Reminder</span>
              </CardTitle>
              <CardDescription>
                Dispatch an interview reminder email linked to a tracked application.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {applications.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  Track or prepare an application first to send an application-linked interview reminder.
                </p>
              ) : (
                <>
                  <select
                    aria-label="Application for interview reminder"
                    value={reminderAppId}
                    onChange={(e) => setReminderAppId(e.target.value)}
                    className="flex h-9 w-full rounded-md border border-input bg-background px-2.5 text-sm"
                  >
                    {applications.map((app) => (
                      <option key={app.id} value={app.id}>
                        {app.job.title} — {app.job.company_name}
                      </option>
                    ))}
                  </select>
                  <Input
                    value={reminderDate}
                    onChange={(e) => setReminderDate(e.target.value)}
                    placeholder="Interview Date & Time"
                  />
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={sendingReminder}
                    onClick={handleSendInterviewReminder}
                    className="w-full"
                  >
                    <CalendarClock className="h-3.5 w-3.5" />
                    <span>{sendingReminder ? "Sending..." : "Send Interview Reminder"}</span>
                  </Button>
                </>
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      {/* Notification History Table + Preview */}
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle className="text-base">Notification History ({history.length})</CardTitle>
              <CardDescription>
                PostgreSQL audit log of recipients, types, delivery statuses, and linked job/application IDs.
              </CardDescription>
            </div>
            <div className="flex flex-wrap gap-2">
              <select
                aria-label="Filter notification type"
                value={filterType}
                onChange={(e) => {
                  const val = e.target.value;
                  setFilterType(val);
                  loadAll(val, filterStatus);
                }}
                className="h-9 rounded-md border border-input bg-background px-2.5 text-xs"
              >
                <option value="">All Types</option>
                {CATEGORY_OPTIONS.map((cat) => (
                  <option key={cat.key} value={cat.key}>
                    {cat.label}
                  </option>
                ))}
              </select>
              <select
                aria-label="Filter delivery status"
                value={filterStatus}
                onChange={(e) => {
                  const val = e.target.value;
                  setFilterStatus(val);
                  loadAll(filterType, val);
                }}
                className="h-9 rounded-md border border-input bg-background px-2.5 text-xs"
              >
                <option value="">All Statuses</option>
                <option value="sent">sent</option>
                <option value="not_configured">not_configured</option>
                <option value="skipped_disabled">skipped_disabled</option>
                <option value="failed">failed</option>
              </select>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {history.length === 0 ? (
            <EmptyState
              icon={Bell}
              title="No notification logs yet"
              description="Send a test email, trigger the daily summary, or run discovery/matching/applications to see notification records here."
            />
          ) : (
            <div className="grid gap-4 lg:grid-cols-12">
              <div className="max-h-96 overflow-y-auto rounded-lg border border-border lg:col-span-7">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border bg-muted/40 text-muted-foreground">
                    <tr>
                      <th className="p-2.5 font-semibold">Recipient</th>
                      <th className="p-2.5 font-semibold">Type</th>
                      <th className="p-2.5 font-semibold">Status</th>
                      <th className="p-2.5 font-semibold">Timestamp</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {history.map((log) => (
                      <tr
                        key={log.id}
                        onClick={() => setSelectedLog(log)}
                        className={`cursor-pointer hover:bg-muted/30 ${
                          selectedLog?.id === log.id ? "bg-primary/5" : ""
                        }`}
                      >
                        <td className="p-2.5 font-mono text-[11px]">{log.recipient}</td>
                        <td className="p-2.5">{log.notification_type}</td>
                        <td className="p-2.5">
                          <Badge variant={deliveryBadgeVariant(log.delivery_status)}>
                            {log.delivery_status}
                          </Badge>
                        </td>
                        <td className="p-2.5 text-muted-foreground">
                          {new Date(log.created_at).toLocaleString()}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {selectedLog ? (
                <div className="space-y-3 rounded-lg border border-border bg-muted/10 p-4 text-xs lg:col-span-5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-foreground">{selectedLog.subject}</span>
                    <Badge variant={deliveryBadgeVariant(selectedLog.delivery_status)}>
                      {selectedLog.delivery_status}
                    </Badge>
                  </div>
                  <div className="space-y-1 text-[11px] text-muted-foreground">
                    <p>
                      <strong>Recipient:</strong> {selectedLog.recipient}
                    </p>
                    <p>
                      <strong>Related Job ID:</strong>{" "}
                      <span className="font-mono">{selectedLog.related_job_id || "—"}</span>
                    </p>
                    <p>
                      <strong>Related Application ID:</strong>{" "}
                      <span className="font-mono">{selectedLog.related_application_id || "—"}</span>
                    </p>
                    {selectedLog.error_message ? (
                      <p className="text-amber-600 dark:text-amber-400">
                        <strong>Note:</strong> {selectedLog.error_message}
                      </p>
                    ) : null}
                  </div>
                  <pre className="max-h-64 overflow-y-auto whitespace-pre-wrap rounded border border-border bg-background p-3 font-sans text-xs leading-relaxed">
                    {selectedLog.body_text}
                  </pre>
                </div>
              ) : null}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
