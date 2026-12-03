"use client";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  AlertCircle,
  AlertTriangle,
  Bot,
  BriefcaseBusiness,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  Download,
  ExternalLink,
  FileCheck2,
  FileText,
  FilterX,
  FlaskConical,
  Kanban,
  Search,
  Send,
  ShieldAlert,
  ShieldCheck,
  Table2,
  XCircle,
} from "lucide-react";

import {
  ApplicationDetailInspector,
  badgeVariantForStatus,
  TRACKING_STATUS_OPTIONS,
} from "@/components/applications/application-detail-inspector";
import { EmptyState } from "@/components/shared/empty-state";
import { PageHeader } from "@/components/shared/page-header";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import {
  approveJobApplication,
  confirmPendingApplication,
  fetchApplicationAdapters,
  fetchApplicationPipeline,
  fetchApplications,
  fetchDashboardStats,
  getApplicationExactResumeDownloadUrl,
  prepareJobApplication,
  recordManualSubmission,
  submitApprovedJobApplication,
  updateApplicationStatus,
  type ApplicationAdapterInfo,
  type ApplicationPipelineCandidate,
  type DashboardStats,
  type JobApplicationRecord,
  type MockScenario,
  type TrackingStatus,
} from "@/lib/api/applications";
import { ApiError } from "@/lib/api/client";
import { getCoverLetterDownloadUrl } from "@/lib/api/cover-letters";
import { getCustomizedDownloadUrl } from "@/lib/api/customized-resumes";

type ViewMode = "table" | "kanban" | "assistant";

function ApplicationsWorkspaceContent() {
  const searchParams = useSearchParams();
  const requestedJobId = searchParams.get("jobId");

  const [viewMode, setViewMode] = React.useState<ViewMode>(
    requestedJobId ? "assistant" : "table",
  );
  const [stats, setStats] = React.useState<DashboardStats | null>(null);
  const [pipeline, setPipeline] = React.useState<ApplicationPipelineCandidate[]>([]);
  const [applications, setApplications] = React.useState<JobApplicationRecord[]>([]);
  const [allCompanies, setAllCompanies] = React.useState<string[]>([]);
  const [adapters, setAdapters] = React.useState<ApplicationAdapterInfo[]>([]);

  const [selectedAppId, setSelectedAppId] = React.useState<string | null>(null);
  const [selectedJobId, setSelectedJobId] = React.useState<string>("");

  // Filters
  const [searchQuery, setSearchQuery] = React.useState("");
  const [companyFilter, setCompanyFilter] = React.useState("");
  const [statusFilter, setStatusFilter] = React.useState("");
  const [dateFrom, setDateFrom] = React.useState("");
  const [dateTo, setDateTo] = React.useState("");

  // Prepare/Approve Assistant state
  const [testMode, setTestMode] = React.useState<boolean>(true);
  const [mockScenario, setMockScenario] = React.useState<MockScenario>("standard");
  const [answers, setAnswers] = React.useState<Record<string, string>>({});
  const [acceptedLegalKeys, setAcceptedLegalKeys] = React.useState<string[]>([]);
  const [manualConfId, setManualConfId] = React.useState("");
  const [manualConfMsg, setManualConfMsg] = React.useState("");
  const [pendingConfId, setPendingConfId] = React.useState("");
  const [pendingConfMsg, setPendingConfMsg] = React.useState("");

  const [loading, setLoading] = React.useState(true);
  const [preparing, setPreparing] = React.useState(false);
  const [approving, setApproving] = React.useState(false);
  const [submitting, setSubmitting] = React.useState(false);
  const [savingManual, setSavingManual] = React.useState(false);
  const [confirmingPending, setConfirmingPending] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const syncDraftFromApplication = React.useCallback((record: JobApplicationRecord | undefined) => {
    if (!record) {
      setAnswers({});
      setAcceptedLegalKeys([]);
      return;
    }
    const nextAnswers: Record<string, string> = {};
    for (const q of record.unknown_questions) {
      nextAnswers[q.key] = q.answer || "";
    }
    setAnswers(nextAnswers);
    setAcceptedLegalKeys(
      record.legal_declarations.filter((l) => l.accepted).map((l) => l.key),
    );
  }, []);

  const loadFilteredApplications = React.useCallback(
    async (
      filters?: Partial<{
        q: string;
        company: string;
        status: string;
        date_from: string;
        date_to: string;
      }>,
    ) => {
      const qVal = filters?.q !== undefined ? filters.q : searchQuery;
      const compVal = filters?.company !== undefined ? filters.company : companyFilter;
      const stVal = filters?.status !== undefined ? filters.status : statusFilter;
      const fromVal = filters?.date_from !== undefined ? filters.date_from : dateFrom;
      const toVal = filters?.date_to !== undefined ? filters.date_to : dateTo;

      const [statsRes, pipeRows, appRows, adapterRows] = await Promise.all([
        fetchDashboardStats(),
        fetchApplicationPipeline(),
        fetchApplications({
          q: qVal,
          company: compVal,
          status: stVal,
          date_from: fromVal,
          date_to: toVal,
        }),
        fetchApplicationAdapters(),
      ]);

      setStats(statsRes);
      setPipeline(pipeRows);
      setApplications(appRows);
      setAdapters(adapterRows);

      const companies = Array.from(
        new Set(pipeRows.map((p) => p.job.company_name).filter(Boolean)),
      ).sort((a, b) => a.localeCompare(b));
      setAllCompanies(companies);

      if (appRows.length > 0) {
        setSelectedAppId((prev) =>
          prev && appRows.some((a) => a.id === prev) ? prev : appRows[0].id,
        );
      } else {
        setSelectedAppId(null);
      }
      return { pipeRows, appRows };
    },
    [searchQuery, companyFilter, statusFilter, dateFrom, dateTo],
  );

  React.useEffect(() => {
    let cancelled = false;
    Promise.all([
      fetchDashboardStats(),
      fetchApplicationPipeline(),
      fetchApplications(),
      fetchApplicationAdapters(),
    ])
      .then(([statsRes, pipeRows, appRows, adapterRows]) => {
        if (cancelled) return;
        setStats(statsRes);
        setPipeline(pipeRows);
        setApplications(appRows);
        setAdapters(adapterRows);

        const companies = Array.from(
          new Set(pipeRows.map((p) => p.job.company_name).filter(Boolean)),
        ).sort((a, b) => a.localeCompare(b));
        setAllCompanies(companies);

        const initialJobId =
          requestedJobId && pipeRows.some((p) => p.job.id === requestedJobId)
            ? requestedJobId
            : appRows[0]?.job_id ?? pipeRows[0]?.job.id ?? "";
        if (initialJobId) {
          setSelectedJobId(initialJobId);
          const matchApp = appRows.find((a) => a.job_id === initialJobId);
          if (matchApp) {
            setSelectedAppId(matchApp.id);
            syncDraftFromApplication(matchApp);
          } else if (appRows[0]) {
            setSelectedAppId(appRows[0].id);
          }
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : "Failed to load application workspace.");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [requestedJobId, syncDraftFromApplication]);

  const selectedTrackedApp =
    applications.find((a) => a.id === selectedAppId) ?? applications[0] ?? null;

  const selectedPipeline = pipeline.find((p) => p.job.id === selectedJobId) ?? null;
  const assistantApplication =
    applications.find((a) => a.job_id === selectedJobId) ?? null;

  function handleSelectAssistantJob(jobId: string) {
    setSelectedJobId(jobId);
    setError(null);
    setNotice(null);
    const match = applications.find((a) => a.job_id === jobId);
    if (match) setSelectedAppId(match.id);
    syncDraftFromApplication(match);
  }

  async function handleApplyFilters(e?: React.FormEvent) {
    if (e) e.preventDefault();
    setError(null);
    try {
      await loadFilteredApplications();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to filter applications.");
    }
  }

  async function handleClearFilters() {
    setSearchQuery("");
    setCompanyFilter("");
    setStatusFilter("");
    setDateFrom("");
    setDateTo("");
    setError(null);
    try {
      await loadFilteredApplications({
        q: "",
        company: "",
        status: "",
        date_from: "",
        date_to: "",
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to reset filters.");
    }
  }

  async function handleQuickStatusChange(applicationId: string, newStatus: TrackingStatus) {
    setError(null);
    setNotice(null);
    try {
      const updated = await updateApplicationStatus(applicationId, { status: newStatus });
      await loadFilteredApplications();
      setSelectedAppId(updated.id);
      setNotice(`Updated ${updated.job.title} status to ${updated.status}.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update status.");
    }
  }

  async function handlePrepare() {
    if (!selectedJobId) return;
    setPreparing(true);
    setError(null);
    setNotice(null);
    try {
      const prepared = await prepareJobApplication({
        job_id: selectedJobId,
        test_mode: testMode,
        mock_scenario: mockScenario,
      });
      await loadFilteredApplications();
      setSelectedAppId(prepared.id);
      syncDraftFromApplication(prepared);
      setNotice(
        prepared.blocked_reason
          ? `Prepared Manual Application Kit (${prepared.blocked_reason.replaceAll("_", " ")}).`
          : `Prepared ${prepared.adapter_name} draft in Playwright. Review and approve before submitting.`,
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to prepare application.");
    } finally {
      setPreparing(false);
    }
  }

  async function handleApprove() {
    if (!assistantApplication) return;
    setApproving(true);
    setError(null);
    setNotice(null);
    try {
      const approved = await approveJobApplication(assistantApplication.id, {
        answers,
        accepted_legal_keys: acceptedLegalKeys,
        approve: true,
      });
      await loadFilteredApplications();
      syncDraftFromApplication(approved);
      setNotice("Explicit approval saved. Status is now Ready to Apply.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not approve application.");
    } finally {
      setApproving(false);
    }
  }

  async function handleSubmit() {
    if (!assistantApplication) return;
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const submitted = await submitApprovedJobApplication(assistantApplication.id);
      await loadFilteredApplications();
      syncDraftFromApplication(submitted);
      if (submitted.status === "Submitted") {
        setNotice(
          `Verified submission complete! Confirmation ID: ${submitted.confirmation_id ?? "Verified"}.`,
        );
      } else if (submitted.status === "Confirmation Pending") {
        setNotice("Portal returned ambiguous receipt — marked Confirmation Pending.");
      } else {
        setError(submitted.last_error || "Submission failed during verification.");
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Submission failed.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleManualSubmit(pendingVerification: boolean) {
    if (!assistantApplication) return;
    setSavingManual(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await recordManualSubmission(assistantApplication.id, {
        confirmation_id: manualConfId.trim() || undefined,
        confirmation_message:
          manualConfMsg.trim() ||
          (pendingVerification
            ? "Submitted manually; awaiting email confirmation."
            : "Submitted manually via external portal."),
        pending_verification: pendingVerification,
      });
      await loadFilteredApplications();
      syncDraftFromApplication(updated);
      setManualConfId("");
      setManualConfMsg("");
      setNotice(`Recorded manual application status: ${updated.status}.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save manual submission.");
    } finally {
      setSavingManual(false);
    }
  }

  async function handleConfirmPending() {
    if (!assistantApplication) return;
    setConfirmingPending(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await confirmPendingApplication(assistantApplication.id, {
        confirmation_id: pendingConfId.trim() || undefined,
        confirmation_message:
          pendingConfMsg.trim() || "Email confirmation received and verified.",
      });
      await loadFilteredApplications();
      syncDraftFromApplication(updated);
      setPendingConfId("");
      setPendingConfMsg("");
      setNotice("Application confirmation verified and finalized as Submitted.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to verify confirmation.");
    } finally {
      setConfirmingPending(false);
    }
  }

  function toggleLegalKey(key: string) {
    setAcceptedLegalKeys((prev) =>
      prev.includes(key) ? prev.filter((item) => item !== key) : [...prev, key],
    );
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-20 w-full rounded-xl" />
        <Skeleton className="h-96 w-full rounded-xl" />
      </div>
    );
  }

  if (pipeline.length === 0) {
    return (
      <div className="space-y-6">
        <PageHeader
          badge={<Badge variant="secondary">Phase 9 &amp; 10 · Tracking</Badge>}
          title="Application Tracking & Assistance"
          description="Centralized table, Kanban board, exact resume archive, notes, activity logs, and Playwright approval assistance."
        />
        <EmptyState
          icon={BriefcaseBusiness}
          title="No discovered jobs in pipeline yet"
          description="Discover jobs first, generate a tailored resume & cover letter, then track and submit applications here."
          action={
            <Button asChild>
              <Link href="/jobs">Go to Job Discovery</Link>
            </Button>
          }
        />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        badge={<Badge variant="secondary">Phase 9 &amp; 10 · ATS Tracker</Badge>}
        title="Application Tracking & Assistance"
        description="Searchable table, Kanban tracker, status & date filters, notes, chronological activity logs, exact submitted resume downloads, and Playwright assistance."
        actions={
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              size="sm"
              variant={viewMode === "table" ? "default" : "outline"}
              onClick={() => setViewMode("table")}
            >
              <Table2 className="h-4 w-4" />
              <span>Table</span>
            </Button>
            <Button
              type="button"
              size="sm"
              variant={viewMode === "kanban" ? "default" : "outline"}
              onClick={() => setViewMode("kanban")}
            >
              <Kanban className="h-4 w-4" />
              <span>Kanban</span>
            </Button>
            <Button
              type="button"
              size="sm"
              variant={viewMode === "assistant" ? "default" : "outline"}
              onClick={() => setViewMode("assistant")}
            >
              <Bot className="h-4 w-4" />
              <span>Prepare &amp; Apply</span>
            </Button>
          </div>
        }
      />

      {error ? (
        <Alert variant="destructive">
          <AlertCircle className="h-4 w-4" />
          <AlertTitle>Application notice</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}

      {notice ? (
        <Alert>
          <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          <AlertTitle>Updated</AlertTitle>
          <AlertDescription>{notice}</AlertDescription>
        </Alert>
      ) : null}

      {/* Live Database Metrics */}
      {stats ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <Card className="p-3.5">
            <p className="text-xs text-muted-foreground">Total Tracked</p>
            <p className="mt-1 text-2xl font-bold">{stats.total_applications_count}</p>
          </Card>
          <Card className="p-3.5">
            <p className="text-xs text-muted-foreground">Awaiting Approval</p>
            <p className="mt-1 text-2xl font-bold">{stats.awaiting_approval_count}</p>
          </Card>
          <Card className="p-3.5">
            <p className="text-xs text-muted-foreground">Submitted</p>
            <p className="mt-1 text-2xl font-bold">{stats.submitted_applications_count}</p>
          </Card>
          <Card className="p-3.5">
            <p className="text-xs text-muted-foreground">Under Review</p>
            <p className="mt-1 text-2xl font-bold">{stats.under_review_count}</p>
          </Card>
          <Card className="p-3.5">
            <p className="text-xs text-muted-foreground">Interview Scheduled</p>
            <p className="mt-1 text-2xl font-bold">{stats.interview_scheduled_count}</p>
          </Card>
          <Card className="p-3.5">
            <p className="text-xs text-muted-foreground">Discovered Jobs</p>
            <p className="mt-1 text-2xl font-bold">{stats.discovered_jobs_count}</p>
          </Card>
        </div>
      ) : null}

      {/* Filter Toolbar (Table & Kanban Views) */}
      {viewMode !== "assistant" ? (
        <Card>
          <CardContent className="pt-5">
            <form onSubmit={handleApplyFilters} className="grid gap-3 md:grid-cols-12">
              <div className="space-y-1 md:col-span-3">
                <Label htmlFor="app-search" className="text-xs">
                  Search
                </Label>
                <div className="relative">
                  <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
                  <Input
                    id="app-search"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Role, company, ref #, notes..."
                    className="pl-8"
                  />
                </div>
              </div>

              <div className="space-y-1 md:col-span-2">
                <Label htmlFor="company-filter" className="text-xs">
                  Company
                </Label>
                <select
                  id="company-filter"
                  value={companyFilter}
                  onChange={(e) => setCompanyFilter(e.target.value)}
                  className="flex h-10 w-full rounded-md border border-input bg-background px-2.5 text-sm"
                >
                  <option value="">All Companies</option>
                  {allCompanies.map((comp) => (
                    <option key={comp} value={comp}>
                      {comp}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1 md:col-span-2">
                <Label htmlFor="status-filter" className="text-xs">
                  Status
                </Label>
                <select
                  id="status-filter"
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  className="flex h-10 w-full rounded-md border border-input bg-background px-2.5 text-sm"
                >
                  <option value="">All Statuses</option>
                  {TRACKING_STATUS_OPTIONS.map((st) => (
                    <option key={st} value={st}>
                      {st}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1 md:col-span-2">
                <Label htmlFor="date-from" className="text-xs">
                  From Date
                </Label>
                <Input
                  id="date-from"
                  type="date"
                  value={dateFrom}
                  onChange={(e) => setDateFrom(e.target.value)}
                />
              </div>

              <div className="space-y-1 md:col-span-2">
                <Label htmlFor="date-to" className="text-xs">
                  To Date
                </Label>
                <Input
                  id="date-to"
                  type="date"
                  value={dateTo}
                  onChange={(e) => setDateTo(e.target.value)}
                />
              </div>

              <div className="flex items-end gap-1.5 md:col-span-1">
                <Button type="submit" size="sm" className="h-10 w-full">
                  Apply
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="h-10 px-2.5"
                  title="Reset filters"
                  onClick={handleClearFilters}
                >
                  <FilterX className="h-4 w-4" />
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      ) : null}

      {/* TABLE VIEW */}
      {viewMode === "table" ? (
        applications.length === 0 ? (
          <EmptyState
            icon={BriefcaseBusiness}
            title="No matching tracked applications"
            description="Prepare an application in Prepare & Apply or adjust your search/status/date filters."
            action={
              <Button type="button" onClick={() => setViewMode("assistant")}>
                <Bot className="h-4 w-4" />
                <span>Open Prepare &amp; Apply</span>
              </Button>
            }
          />
        ) : (
          <Card>
            <CardContent className="overflow-x-auto p-0">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border bg-muted/40 text-muted-foreground">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Company &amp; Role</th>
                    <th className="px-4 py-3 font-semibold">Source</th>
                    <th className="px-4 py-3 font-semibold">Match</th>
                    <th className="px-4 py-3 font-semibold">Documents Used</th>
                    <th className="px-4 py-3 font-semibold">Applied / Updated</th>
                    <th className="px-4 py-3 font-semibold">Ref #</th>
                    <th className="px-4 py-3 font-semibold">Status</th>
                    <th className="px-4 py-3 font-semibold text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {applications.map((app) => {
                    const isSelected = selectedTrackedApp?.id === app.id;
                    return (
                      <tr
                        key={app.id}
                        className={`transition-colors hover:bg-muted/30 ${
                          isSelected ? "bg-primary/5" : ""
                        }`}
                      >
                        <td className="px-4 py-3">
                          <button
                            type="button"
                            onClick={() => setSelectedAppId(app.id)}
                            className="text-left"
                          >
                            <p className="font-semibold text-foreground">{app.job.title}</p>
                            <p className="text-muted-foreground">{app.job.company_name}</p>
                          </button>
                        </td>
                        <td className="px-4 py-3 text-muted-foreground">
                          {app.job.primary_source_name}
                        </td>
                        <td className="px-4 py-3">
                          {app.match_score !== null && app.match_score !== undefined ? (
                            <Badge variant="secondary">{app.match_score}%</Badge>
                          ) : (
                            "—"
                          )}
                        </td>
                        <td className="px-4 py-3">
                          <div className="flex flex-wrap gap-1.5">
                            {app.customized_resume_version_id ? (
                              <a
                                href={getApplicationExactResumeDownloadUrl(app.id, "pdf")}
                                className="inline-flex items-center gap-1 rounded border border-border px-2 py-0.5 text-[11px] font-medium hover:bg-muted"
                              >
                                <Download className="h-3 w-3" />
                                Resume v{app.customized_resume_version_number ?? "?"}
                              </a>
                            ) : (
                              <span className="text-muted-foreground">None</span>
                            )}
                            {app.cover_letter_version_id ? (
                              <a
                                href={getCoverLetterDownloadUrl(app.cover_letter_version_id, "pdf")}
                                className="inline-flex items-center gap-1 rounded border border-border px-2 py-0.5 text-[11px] font-medium hover:bg-muted"
                              >
                                <Download className="h-3 w-3" />
                                Letter
                              </a>
                            ) : null}
                          </div>
                        </td>
                        <td className="px-4 py-3 text-muted-foreground">
                          <div>
                            {app.submitted_at
                              ? new Date(app.submitted_at).toLocaleDateString()
                              : "Draft"}
                          </div>
                          <div className="text-[10px]">
                            Upd: {new Date(app.updated_at).toLocaleDateString()}
                          </div>
                        </td>
                        <td className="px-4 py-3 font-mono text-[11px]">
                          {app.confirmation_id || "—"}
                        </td>
                        <td className="px-4 py-3">
                          <select
                            aria-label={`Status for ${app.job.title}`}
                            value={
                              TRACKING_STATUS_OPTIONS.includes(app.status as TrackingStatus)
                                ? app.status
                                : "Submitted"
                            }
                            onChange={(e) =>
                              handleQuickStatusChange(app.id, e.target.value as TrackingStatus)
                            }
                            className="h-8 rounded-md border border-input bg-background px-2 text-xs"
                          >
                            {TRACKING_STATUS_OPTIONS.map((st) => (
                              <option key={st} value={st}>
                                {st}
                              </option>
                            ))}
                          </select>
                        </td>
                        <td className="px-4 py-3 text-right">
                          <div className="flex justify-end gap-1.5">
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              onClick={() => setSelectedAppId(app.id)}
                            >
                              Details
                            </Button>
                            <Button asChild variant="ghost" size="sm">
                              <a
                                href={app.job.application_url}
                                target="_blank"
                                rel="noreferrer"
                                title="Open original job listing"
                              >
                                <ExternalLink className="h-3.5 w-3.5" />
                              </a>
                            </Button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </CardContent>
          </Card>
        )
      ) : null}

      {/* KANBAN BOARD VIEW */}
      {viewMode === "kanban" ? (
        <div className="flex gap-4 overflow-x-auto pb-3">
          {TRACKING_STATUS_OPTIONS.map((columnStatus) => {
            const columnApps = applications.filter((a) => a.status === columnStatus);
            return (
              <Card key={columnStatus} className="w-72 shrink-0 bg-muted/20">
                <CardHeader className="p-3.5 pb-2">
                  <div className="flex items-center justify-between gap-2">
                    <CardTitle className="text-xs font-semibold uppercase tracking-wide">
                      {columnStatus}
                    </CardTitle>
                    <Badge variant={badgeVariantForStatus(columnStatus)}>{columnApps.length}</Badge>
                  </div>
                </CardHeader>
                <CardContent className="space-y-2.5 p-3 pt-1">
                  {columnApps.length === 0 ? (
                    <p className="rounded border border-dashed border-border p-3 text-center text-[11px] text-muted-foreground">
                      No applications
                    </p>
                  ) : (
                    columnApps.map((app) => (
                      <div
                        key={app.id}
                        className={`space-y-2 rounded-lg border bg-card p-3 text-xs shadow-sm ${
                          selectedTrackedApp?.id === app.id
                            ? "border-primary"
                            : "border-border"
                        }`}
                      >
                        <button
                          type="button"
                          onClick={() => setSelectedAppId(app.id)}
                          className="w-full text-left"
                        >
                          <p className="font-semibold text-foreground">{app.job.title}</p>
                          <p className="text-muted-foreground">{app.job.company_name}</p>
                        </button>

                        <div className="flex flex-wrap gap-1">
                          {app.match_score !== null && app.match_score !== undefined ? (
                            <Badge variant="secondary" className="text-[10px]">
                              {app.match_score}% match
                            </Badge>
                          ) : null}
                          {app.confirmation_id ? (
                            <Badge variant="outline" className="font-mono text-[10px]">
                              {app.confirmation_id}
                            </Badge>
                          ) : null}
                        </div>

                        <select
                          aria-label={`Move ${app.job.title}`}
                          value={columnStatus}
                          onChange={(e) =>
                            handleQuickStatusChange(app.id, e.target.value as TrackingStatus)
                          }
                          className="h-7 w-full rounded border border-input bg-background px-1.5 text-[11px]"
                        >
                          {TRACKING_STATUS_OPTIONS.map((st) => (
                            <option key={st} value={st}>
                              Move → {st}
                            </option>
                          ))}
                        </select>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            );
          })}
        </div>
      ) : null}

      {/* SELECTED APPLICATION INSPECTOR (Table & Kanban Views) */}
      {viewMode !== "assistant" && selectedTrackedApp ? (
        <ApplicationDetailInspector
          key={selectedTrackedApp.id}
          application={selectedTrackedApp}
          onUpdated={async (updated, msg) => {
            await loadFilteredApplications();
            setSelectedAppId(updated.id);
            setNotice(msg);
          }}
          onError={(msg) => setError(msg)}
        />
      ) : null}

      {/* PREPARE & APPLY PLAYWRIGHT ASSISTANT VIEW (Phase 9) */}
      {viewMode === "assistant" ? (
        <div className="space-y-6">
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2 text-sm">
                <Bot className="h-4 w-4 text-primary" />
                <span>Registered Application Adapters</span>
              </CardTitle>
              <CardDescription>
                Ruru only claims automated support for adapters that have been built and tested. External sites fall back safely to Manual Application.
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-3 md:grid-cols-2">
              {adapters.map((adapter) => (
                <div
                  key={adapter.name}
                  className="flex flex-col justify-between gap-1 rounded-lg border border-border p-3 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-foreground">{adapter.label}</span>
                    <Badge variant={adapter.tested_and_supported ? "success" : "outline"}>
                      {adapter.tested_and_supported ? "Tested Playwright" : "Manual Assist Only"}
                    </Badge>
                  </div>
                  <p className="text-muted-foreground">{adapter.notes}</p>
                </div>
              ))}
            </CardContent>
          </Card>

          <div className="grid gap-6 lg:grid-cols-12">
            <Card className="lg:col-span-4">
              <CardHeader className="pb-3">
                <CardTitle className="text-base">Discovered Jobs ({pipeline.length})</CardTitle>
                <CardDescription>Select a job to prepare via Playwright or manual kit.</CardDescription>
              </CardHeader>
              <CardContent className="max-h-[680px] space-y-2 overflow-y-auto">
                {pipeline.map((item) => {
                  const isSelected = item.job.id === selectedJobId;
                  return (
                    <button
                      key={item.job.id}
                      type="button"
                      onClick={() => handleSelectAssistantJob(item.job.id)}
                      className={`w-full rounded-lg border p-3 text-left transition-colors ${
                        isSelected
                          ? "border-primary bg-primary/5"
                          : "border-border hover:bg-muted/40"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="truncate text-sm font-semibold text-foreground">
                            {item.job.title}
                          </p>
                          <p className="truncate text-xs text-muted-foreground">
                            {item.job.company_name}
                          </p>
                        </div>
                        <Badge
                          variant={badgeVariantForStatus(item.computed_stage)}
                          className="shrink-0 text-[10px]"
                        >
                          {item.computed_stage}
                        </Badge>
                      </div>
                      <div className="mt-2 flex flex-wrap gap-1.5 text-[11px] text-muted-foreground">
                        <span>{item.has_customized_resume ? "✓ Resume Ready" : "○ No Tailored Resume"}</span>
                        <span>·</span>
                        <span>{item.has_cover_letter ? "✓ Cover Letter" : "○ Optional Letter"}</span>
                      </div>
                    </button>
                  );
                })}
              </CardContent>
            </Card>

            <div className="space-y-6 lg:col-span-8">
              {selectedPipeline ? (
                <Card>
                  <CardHeader className="pb-3">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <CardTitle className="text-lg">
                          {selectedPipeline.job.title} — {selectedPipeline.job.company_name}
                        </CardTitle>
                        <CardDescription className="mt-1 flex flex-wrap items-center gap-2">
                          <span>Stage:</span>
                          <Badge variant={badgeVariantForStatus(selectedPipeline.computed_stage)}>
                            {selectedPipeline.computed_stage}
                          </Badge>
                          {assistantApplication?.confirmation_id ? (
                            <Badge variant="success">
                              Conf ID: {assistantApplication.confirmation_id}
                            </Badge>
                          ) : null}
                        </CardDescription>
                      </div>

                      <div className="flex flex-wrap gap-2">
                        {selectedPipeline.customized_resume_version_id ? (
                          <Button asChild variant="outline" size="sm">
                            <a
                              href={getCustomizedDownloadUrl(
                                selectedPipeline.customized_resume_version_id,
                                "pdf",
                              )}
                            >
                              <Download className="h-3.5 w-3.5" />
                              <span>Resume PDF</span>
                            </a>
                          </Button>
                        ) : (
                          <Button asChild variant="outline" size="sm">
                            <Link href={`/customized-resumes?jobId=${selectedPipeline.job.id}`}>
                              <FileText className="h-3.5 w-3.5" />
                              <span>Generate Resume First</span>
                            </Link>
                          </Button>
                        )}
                        {selectedPipeline.cover_letter_version_id ? (
                          <Button asChild variant="outline" size="sm">
                            <a
                              href={getCoverLetterDownloadUrl(
                                selectedPipeline.cover_letter_version_id,
                                "pdf",
                              )}
                            >
                              <Download className="h-3.5 w-3.5" />
                              <span>Cover Letter PDF</span>
                            </a>
                          </Button>
                        ) : null}
                      </div>
                    </div>
                  </CardHeader>

                  <Separator />

                  <CardContent className="space-y-5 pt-5">
                    {(!assistantApplication ||
                      !["Submitted", "Under Review", "Interview Scheduled", "Confirmation Pending"].includes(
                        assistantApplication.status,
                      )) ? (
                      <div className="space-y-4 rounded-lg border border-border bg-muted/20 p-4">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <FlaskConical className="h-4 w-4 text-primary" />
                            <span className="text-sm font-semibold">
                              Playwright Preparation Mode
                            </span>
                          </div>
                          <label className="flex cursor-pointer items-center gap-2 text-xs font-medium">
                            <input
                              type="checkbox"
                              checked={testMode}
                              onChange={(e) => setTestMode(e.target.checked)}
                            />
                            <span>Use Local Mock Application Portal (Test Mode)</span>
                          </label>
                        </div>

                        <div className="grid gap-3 sm:grid-cols-12">
                          {testMode ? (
                            <div className="space-y-1.5 sm:col-span-7">
                              <Label htmlFor="mock-scenario-select">Mock Portal Test Scenario</Label>
                              <select
                                id="mock-scenario-select"
                                value={mockScenario}
                                onChange={(e) => setMockScenario(e.target.value as MockScenario)}
                                className="flex h-9 w-full rounded-md border border-input bg-background px-2.5 text-sm"
                              >
                                <option value="standard">
                                  Standard Form (Verified Fields + Screening Q&amp;A + Legal Cert)
                                </option>
                                <option value="captcha">
                                  CAPTCHA Gate (Stops Cleanly Without Bypassing)
                                </option>
                                <option value="auth_wall">
                                  Login / Auth Wall (Stops Cleanly Without Bypassing)
                                </option>
                                <option value="ambiguous_confirmation">
                                  Ambiguous Receipt (Transitions to Confirmation Pending)
                                </option>
                              </select>
                            </div>
                          ) : (
                            <div className="space-y-1 text-xs sm:col-span-7">
                              <p className="font-medium text-muted-foreground">Live External Job URL</p>
                              <p className="truncate font-mono text-foreground">
                                {selectedPipeline.job.application_url}
                              </p>
                            </div>
                          )}

                          <div className="flex items-end sm:col-span-5">
                            <Button
                              type="button"
                              onClick={handlePrepare}
                              disabled={preparing}
                              className="h-9 w-full"
                            >
                              <Bot className="h-4 w-4" />
                              <span>
                                {preparing
                                  ? "Inspecting Form..."
                                  : assistantApplication
                                    ? "Re-inspect & Prepare Draft"
                                    : "Prepare Application"}
                              </span>
                            </Button>
                          </div>
                        </div>
                      </div>
                    ) : null}

                    {assistantApplication?.status === "Submitted" ? (
                      <Alert>
                        <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                        <AlertTitle>Verified Submission Complete</AlertTitle>
                        <AlertDescription className="space-y-1">
                          <p>
                            <strong>Confirmation ID:</strong>{" "}
                            {assistantApplication.confirmation_id || "Recorded"}
                          </p>
                          <p>{assistantApplication.confirmation_message}</p>
                        </AlertDescription>
                      </Alert>
                    ) : null}

                    {assistantApplication?.status === "Confirmation Pending" ? (
                      <Card className="border-amber-500/40 bg-amber-500/5">
                        <CardHeader className="pb-2">
                          <CardTitle className="flex items-center gap-2 text-sm">
                            <Clock className="h-4 w-4 text-amber-600" />
                            <span>Confirmation Pending Verification</span>
                          </CardTitle>
                          <CardDescription>
                            {assistantApplication.confirmation_message ||
                              "Verify confirmation email before marking Submitted."}
                          </CardDescription>
                        </CardHeader>
                        <CardContent className="grid gap-3 sm:grid-cols-3">
                          <Input
                            value={pendingConfId}
                            onChange={(e) => setPendingConfId(e.target.value)}
                            placeholder="Confirmation ID"
                          />
                          <Input
                            value={pendingConfMsg}
                            onChange={(e) => setPendingConfMsg(e.target.value)}
                            placeholder="Verification note"
                          />
                          <Button
                            type="button"
                            size="sm"
                            disabled={confirmingPending}
                            onClick={handleConfirmPending}
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            <span>{confirmingPending ? "Saving..." : "Verify & Mark Submitted"}</span>
                          </Button>
                        </CardContent>
                      </Card>
                    ) : null}

                    {assistantApplication?.status === "Failed" && assistantApplication.last_error ? (
                      <Alert variant="destructive">
                        <XCircle className="h-4 w-4" />
                        <AlertTitle>Submission Verification Failed</AlertTitle>
                        <AlertDescription>{assistantApplication.last_error}</AlertDescription>
                      </Alert>
                    ) : null}

                    {assistantApplication ? (
                      <div className="space-y-5">
                        {(!assistantApplication.automation_supported ||
                          assistantApplication.execution_mode === "manual") ? (
                          <Card className="border-amber-500/40 bg-amber-500/5">
                            <CardHeader className="pb-2">
                              <CardTitle className="flex items-center gap-2 text-sm">
                                <ShieldAlert className="h-4 w-4 text-amber-600" />
                                <span>
                                  Manual Application Required (
                                  {assistantApplication.blocked_reason?.replaceAll("_", " ") ??
                                    "untested site"}
                                  )
                                </span>
                              </CardTitle>
                              <CardDescription>
                                {assistantApplication.last_error ||
                                  "Automation stopped cleanly to respect site restrictions."}
                              </CardDescription>
                            </CardHeader>
                            <CardContent className="space-y-4 text-xs">
                              <div className="flex flex-wrap gap-2">
                                <Button asChild size="sm">
                                  <a
                                    href={selectedPipeline.job.application_url}
                                    target="_blank"
                                    rel="noreferrer"
                                  >
                                    <ExternalLink className="h-3.5 w-3.5" />
                                    <span>Open Original Job Application URL</span>
                                  </a>
                                </Button>
                                {assistantApplication.customized_resume_version_id ? (
                                  <Button asChild variant="outline" size="sm">
                                    <a
                                      href={getApplicationExactResumeDownloadUrl(
                                        assistantApplication.id,
                                        "pdf",
                                      )}
                                    >
                                      <Download className="h-3.5 w-3.5" />
                                      <span>Download Exact Tailored Resume</span>
                                    </a>
                                  </Button>
                                ) : null}
                              </div>

                              {!["Submitted", "Under Review", "Interview Scheduled"].includes(
                                assistantApplication.status,
                              ) ? (
                                <div className="grid gap-2 border-t border-border pt-3 sm:grid-cols-12">
                                  <Input
                                    value={manualConfId}
                                    onChange={(e) => setManualConfId(e.target.value)}
                                    placeholder="Manual Confirmation ID"
                                    className="sm:col-span-4"
                                  />
                                  <Input
                                    value={manualConfMsg}
                                    onChange={(e) => setManualConfMsg(e.target.value)}
                                    placeholder="Notes / receipt reference"
                                    className="sm:col-span-4"
                                  />
                                  <div className="flex gap-2 sm:col-span-4">
                                    <Button
                                      type="button"
                                      size="sm"
                                      disabled={savingManual}
                                      onClick={() => handleManualSubmit(false)}
                                    >
                                      <span>Mark Submitted</span>
                                    </Button>
                                    <Button
                                      type="button"
                                      size="sm"
                                      variant="outline"
                                      disabled={savingManual}
                                      onClick={() => handleManualSubmit(true)}
                                    >
                                      <span>Pending</span>
                                    </Button>
                                  </div>
                                </div>
                              ) : null}
                            </CardContent>
                          </Card>
                        ) : null}

                        <div className="space-y-3">
                          <h4 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                            <FileCheck2 className="h-4 w-4 text-primary" />
                            <span>Verified Candidate Details &amp; Attached Documents</span>
                          </h4>
                          <div className="grid gap-2 rounded-lg border border-border p-3 text-xs sm:grid-cols-2">
                            {Object.entries(assistantApplication.filled_payload)
                              .filter(([k]) => k !== "cover_letter_text")
                              .map(([key, val]) => (
                                <div
                                  key={key}
                                  className="flex justify-between gap-2 border-b border-border/50 pb-1"
                                >
                                  <span className="font-medium text-muted-foreground">
                                    {key.replaceAll("_", " ")}
                                  </span>
                                  <span className="truncate font-mono text-foreground">
                                    {val || "—"}
                                  </span>
                                </div>
                              ))}
                          </div>
                        </div>

                        {assistantApplication.execution_mode === "playwright" &&
                        !["Submitted", "Under Review", "Interview Scheduled", "Confirmation Pending"].includes(
                          assistantApplication.status,
                        ) ? (
                          <div className="space-y-4 rounded-lg border border-primary/20 bg-primary/5 p-4">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <h4 className="flex items-center gap-2 text-sm font-semibold text-foreground">
                                <ClipboardCheck className="h-4 w-4 text-primary" />
                                <span>Review Unknown Questions &amp; Explicit Approval</span>
                              </h4>
                              <Badge variant={assistantApplication.user_approved ? "success" : "warning"}>
                                {assistantApplication.user_approved
                                  ? "Approved by User"
                                  : "Awaiting User Approval"}
                              </Badge>
                            </div>

                            {assistantApplication.unknown_questions.length > 0 ? (
                              <div className="space-y-3">
                                <p className="text-xs text-muted-foreground">
                                  Ruru never fabricates responses. Answer the employer&apos;s questions below:
                                </p>
                                {assistantApplication.unknown_questions.map((q) => (
                                  <div key={q.key} className="space-y-1.5">
                                    <Label htmlFor={`q-${q.key}`} className="text-xs font-semibold">
                                      {q.label} {q.required ? "*" : ""}
                                    </Label>
                                    {q.field_type === "select" && q.options.length > 0 ? (
                                      <select
                                        id={`q-${q.key}`}
                                        value={answers[q.key] ?? ""}
                                        onChange={(e) =>
                                          setAnswers((prev) => ({
                                            ...prev,
                                            [q.key]: e.target.value,
                                          }))
                                        }
                                        className="flex h-9 w-full rounded-md border border-input bg-background px-2.5 text-sm"
                                      >
                                        <option value="">Select an answer...</option>
                                        {q.options.map((opt) => (
                                          <option key={opt} value={opt}>
                                            {opt}
                                          </option>
                                        ))}
                                      </select>
                                    ) : (
                                      <Textarea
                                        id={`q-${q.key}`}
                                        rows={3}
                                        value={answers[q.key] ?? ""}
                                        onChange={(e) =>
                                          setAnswers((prev) => ({
                                            ...prev,
                                            [q.key]: e.target.value,
                                          }))
                                        }
                                        placeholder="Write your truthful answer..."
                                      />
                                    )}
                                  </div>
                                ))}
                              </div>
                            ) : null}

                            {assistantApplication.legal_declarations.length > 0 ? (
                              <div className="space-y-2 border-t border-border pt-3">
                                <p className="flex items-center gap-1.5 text-xs font-semibold text-foreground">
                                  <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                                  <span>Legal Declarations (Must be checked manually by you)</span>
                                </p>
                                {assistantApplication.legal_declarations.map((leg) => (
                                  <label
                                    key={leg.key}
                                    className="flex cursor-pointer items-start gap-2 rounded-md border border-border bg-background p-2.5 text-xs"
                                  >
                                    <input
                                      type="checkbox"
                                      checked={acceptedLegalKeys.includes(leg.key)}
                                      onChange={() => toggleLegalKey(leg.key)}
                                      className="mt-0.5"
                                    />
                                    <span>{leg.label}</span>
                                  </label>
                                ))}
                              </div>
                            ) : null}

                            <div className="flex flex-wrap items-center gap-3 pt-2">
                              <Button
                                type="button"
                                variant="outline"
                                disabled={approving}
                                onClick={handleApprove}
                              >
                                <ShieldCheck className="h-4 w-4" />
                                <span>
                                  {approving ? "Saving Approval..." : "Save Answers & Approve Draft"}
                                </span>
                              </Button>

                              <Button
                                type="button"
                                disabled={
                                  submitting ||
                                  !assistantApplication.user_approved ||
                                  assistantApplication.status !== "Ready to Apply"
                                }
                                onClick={handleSubmit}
                              >
                                <Send className="h-4 w-4" />
                                <span>
                                  {submitting
                                    ? "Submitting via Playwright..."
                                    : "Submit Approved Application"}
                                </span>
                              </Button>
                            </div>
                          </div>
                        ) : null}
                      </div>
                    ) : (
                      <p className="text-sm text-muted-foreground">
                        Click <strong>Prepare Application</strong> above to inspect the portal, attach your documents, and generate an approval preview.
                      </p>
                    )}
                  </CardContent>
                </Card>
              ) : null}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

export default function ApplicationTrackerPage() {
  return (
    <React.Suspense
      fallback={
        <div className="space-y-6">
          <Skeleton className="h-20 w-full rounded-xl" />
          <Skeleton className="h-96 w-full rounded-xl" />
        </div>
      }
    >
      <ApplicationsWorkspaceContent />
    </React.Suspense>
  );
}
