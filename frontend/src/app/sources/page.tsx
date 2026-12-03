"use client";

import * as React from "react";
import { AlertCircle, CheckCircle2, Globe, Plus, Send } from "lucide-react";

import { EmptyState } from "@/components/shared/empty-state";
import { PageHeader } from "@/components/shared/page-header";
import { SourceCard } from "@/components/sources/source-card";
import { SourceFormCard } from "@/components/sources/source-form-card";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/client";
import {
  createJobSource,
  deleteJobSource,
  fetchJobSources,
  fetchSourceAdapters,
  testJobSource,
  toggleJobSource,
  updateJobSource,
  type AdapterMetadata,
  type JobSource,
  type JobSourceCreatePayload,
  type JobSourceUpdatePayload,
  type SourceType,
} from "@/lib/api/job-sources";

const FILTER_TABS: Array<{ value: SourceType | "all"; label: string }> = [
  { value: "all", label: "All Sources" },
  { value: "job_website", label: "Job Websites" },
  { value: "company_career_page", label: "Company Career Pages" },
  { value: "telegram", label: "Telegram" },
  { value: "rss_feed", label: "RSS Feeds" },
  { value: "other", label: "Other" },
];

export default function JobSourcesPage() {
  const [sources, setSources] = React.useState<JobSource[]>([]);
  const [adapters, setAdapters] = React.useState<AdapterMetadata[]>([]);
  const [filterType, setFilterType] = React.useState<SourceType | "all">("all");
  const [loading, setLoading] = React.useState(true);

  const [showForm, setShowForm] = React.useState(false);
  const [editingSource, setEditingSource] = React.useState<JobSource | null>(null);
  const [submittingForm, setSubmittingForm] = React.useState(false);
  const [formError, setFormError] = React.useState<string | null>(null);

  const [testingId, setTestingId] = React.useState<string | null>(null);
  const [togglingId, setTogglingId] = React.useState<string | null>(null);
  const [deletingId, setDeletingId] = React.useState<string | null>(null);

  const [banner, setBanner] = React.useState<{
    type: "success" | "error";
    title: string;
    message: string;
  } | null>(null);

  React.useEffect(() => {
    let active = true;

    Promise.all([fetchJobSources(), fetchSourceAdapters()])
      .then(([loadedSources, loadedAdapters]) => {
        if (!active) return;
        setSources(loadedSources);
        setAdapters(loadedAdapters);
      })
      .catch((err) => {
        if (!active) return;
        setBanner({
          type: "error",
          title: "Failed to load job sources",
          message: err instanceof ApiError ? err.message : "Unable to load configured job sources.",
        });
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  const handleOpenCreate = () => {
    setEditingSource(null);
    setFormError(null);
    setShowForm(true);
  };

  const handleOpenEdit = (source: JobSource) => {
    setEditingSource(source);
    setFormError(null);
    setShowForm(true);
  };

  const handleCreate = async (payload: JobSourceCreatePayload) => {
    setFormError(null);
    setSubmittingForm(true);
    try {
      const created = await createJobSource(payload);
      setSources((prev) => [created, ...prev]);
      setShowForm(false);
      setBanner({
        type: "success",
        title: "Job source added",
        message: `"${created.name}" has been configured. Click Test Connection to verify reachability.`,
      });
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Unable to create job source.");
    } finally {
      setSubmittingForm(false);
    }
  };

  const handleUpdate = async (sourceId: string, payload: JobSourceUpdatePayload) => {
    setFormError(null);
    setSubmittingForm(true);
    try {
      const updated = await updateJobSource(sourceId, payload);
      setSources((prev) => prev.map((src) => (src.id === sourceId ? updated : src)));
      setShowForm(false);
      setEditingSource(null);
      setBanner({
        type: "success",
        title: "Job source updated",
        message: `"${updated.name}" settings saved.`,
      });
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Unable to update job source.");
    } finally {
      setSubmittingForm(false);
    }
  };

  const handleToggle = async (sourceId: string, nextEnabled: boolean) => {
    setBanner(null);
    setTogglingId(sourceId);
    try {
      const updated = await toggleJobSource(sourceId, nextEnabled);
      setSources((prev) => prev.map((src) => (src.id === sourceId ? updated : src)));
    } catch (err) {
      setBanner({
        type: "error",
        title: "Toggle failed",
        message: err instanceof ApiError ? err.message : "Unable to change source status.",
      });
    } finally {
      setTogglingId(null);
    }
  };

  const handleTest = async (sourceId: string) => {
    setBanner(null);
    setTestingId(sourceId);
    try {
      const res = await testJobSource(sourceId);
      setSources((prev) => prev.map((src) => (src.id === sourceId ? res.source : src)));
      setBanner({
        type: res.test_result.ok ? "success" : "error",
        title: res.test_result.ok ? "Connection verified" : "Connection check failed",
        message: res.test_result.message,
      });
    } catch (err) {
      setBanner({
        type: "error",
        title: "Connection test error",
        message: err instanceof ApiError ? err.message : "Failed to test job source.",
      });
    } finally {
      setTestingId(null);
    }
  };

  const handleDelete = async (sourceId: string) => {
    setBanner(null);
    setDeletingId(sourceId);
    try {
      await deleteJobSource(sourceId);
      setSources((prev) => prev.filter((src) => src.id !== sourceId));
      setBanner({
        type: "success",
        title: "Job source removed",
        message: "The job source has been deleted.",
      });
    } catch (err) {
      setBanner({
        type: "error",
        title: "Delete failed",
        message: err instanceof ApiError ? err.message : "Failed to remove job source.",
      });
    } finally {
      setDeletingId(null);
    }
  };

  const filteredSources =
    filterType === "all" ? sources : sources.filter((src) => src.source_type === filterType);

  const enabledCount = sources.filter((s) => s.is_enabled).length;
  const connectedCount = sources.filter((s) => s.connection_status === "connected").length;
  const issueCount = sources.filter(
    (s) => s.is_enabled && (s.connection_status === "error" || s.connection_status === "blocked")
  ).length;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Job Sources"
        description="Add, configure, test, and toggle authorized job boards, company portals, Telegram channels, and RSS feeds."
        badge={<Badge variant="secondary">{sources.length} configured</Badge>}
        actions={
          <Button type="button" size="sm" onClick={handleOpenCreate}>
            <Plus className="h-3.5 w-3.5" />
            <span>Add Job Source</span>
          </Button>
        }
      />

      {/* Summary Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Total Sources</CardDescription>
            <CardTitle className="text-2xl">{sources.length}</CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Enabled</CardDescription>
            <CardTitle className="text-2xl">{enabledCount}</CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Connected</CardDescription>
            <CardTitle className="text-2xl text-emerald-600 dark:text-emerald-400">
              {connectedCount}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Needs Attention</CardDescription>
            <CardTitle className="text-2xl text-amber-600 dark:text-amber-400">
              {issueCount}
            </CardTitle>
          </CardHeader>
        </Card>
      </div>

      {banner ? (
        <Alert variant={banner.type === "error" ? "destructive" : "success"}>
          {banner.type === "error" ? (
            <AlertCircle className="h-4 w-4" />
          ) : (
            <CheckCircle2 className="h-4 w-4" />
          )}
          <AlertTitle>{banner.title}</AlertTitle>
          <AlertDescription>{banner.message}</AlertDescription>
        </Alert>
      ) : null}

      {showForm ? (
        <SourceFormCard
          key={editingSource?.id ?? "new-source"}
          adapters={adapters}
          editingSource={editingSource}
          submitting={submittingForm}
          serverError={formError}
          onCancel={() => {
            setShowForm(false);
            setEditingSource(null);
            setFormError(null);
          }}
          onCreate={handleCreate}
          onUpdate={handleUpdate}
        />
      ) : null}

      {/* Type Filter Tabs */}
      <div className="flex flex-wrap items-center gap-1.5">
        {FILTER_TABS.map((tab) => (
          <Button
            key={tab.value}
            type="button"
            variant={filterType === tab.value ? "default" : "outline"}
            size="sm"
            onClick={() => setFilterType(tab.value)}
          >
            {tab.label}
          </Button>
        ))}
      </div>

      {/* Sources List */}
      {loading ? (
        <div className="space-y-4">
          <Skeleton className="h-32 w-full rounded-xl" />
          <Skeleton className="h-32 w-full rounded-xl" />
        </div>
      ) : filteredSources.length === 0 ? (
        <EmptyState
          icon={Globe}
          title={sources.length === 0 ? "No job sources configured yet" : "No sources in this category"}
          description="Add a job website API, company career page, RSS feed, or authorized Telegram Bot API channel to test connectivity."
          phaseLabel="Phase 4 Source Management"
          action={
            <Button type="button" size="sm" onClick={handleOpenCreate}>
              <Plus className="h-3.5 w-3.5" />
              <span>Add Your First Source</span>
            </Button>
          }
        />
      ) : (
        <div className="space-y-4">
          {filteredSources.map((source) => (
            <SourceCard
              key={source.id}
              source={source}
              testing={testingId === source.id}
              toggling={togglingId === source.id}
              deleting={deletingId === source.id}
              onTest={(id) => void handleTest(id)}
              onToggle={(id, next) => void handleToggle(id, next)}
              onEdit={handleOpenEdit}
              onDelete={(id) => void handleDelete(id)}
            />
          ))}
        </div>
      )}

      {/* Permitted Telegram & Compliance Guide */}
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <Send className="h-4 w-4 text-primary" />
            <CardTitle className="text-sm">Authorized Integration &amp; Telegram Setup Guide</CardTitle>
          </div>
          <CardDescription>
            Ruru Assistant prioritizes official APIs and RSS feeds and never bypasses CAPTCHAs,
            login gates, or website restrictions.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 text-xs text-muted-foreground sm:grid-cols-2">
          <div className="space-y-1.5 rounded-lg border border-border p-3.5">
            <p className="font-semibold text-foreground">
              Telegram Channels (Joined Public or Bot-Enabled)
            </p>
            <ol className="list-decimal space-y-1 pl-4">
              <li>
                <strong>Public channel you joined:</strong> Enter{" "}
                <code className="font-mono">https://t.me/channel_name</code> and leave Bot Token
                blank (uses Telegram&apos;s public <code className="font-mono">t.me/s/</code> feed).
              </li>
              <li>
                <strong>Private group/channel you manage:</strong> Create a free bot via{" "}
                <code className="font-mono">@BotFather</code>, add it to the chat, and paste its Bot
                Token.
              </li>
              <li>
                <strong>Private channel you only joined:</strong> Forward job posts to a personal
                channel where your bot is added so Ruru never bypasses private Telegram auth.
              </li>
            </ol>
          </div>
          <div className="space-y-1.5 rounded-lg border border-border p-3.5">
            <p className="font-semibold text-foreground">Websites, Career Pages &amp; RSS</p>
            <ul className="list-disc space-y-1 pl-4">
              <li>Prefer direct RSS/Atom XML feeds or official ATS/board JSON APIs (Greenhouse, Lever, Remotive, Arbeitnow).</li>
              <li>Pages protected by Cloudflare Turnstile, reCAPTCHA, hCaptcha, or login walls are flagged as Restricted and never bypassed.</li>
              <li>Scheduled background job extraction will be activated in the next phase.</li>
            </ul>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
