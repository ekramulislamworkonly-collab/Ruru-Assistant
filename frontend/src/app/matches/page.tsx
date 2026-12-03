"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertCircle,
  Building2,
  CheckCircle2,
  Compass,
  FileText,
  MapPin,
  RefreshCw,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";

import { MatchDetailCard } from "@/components/matching/match-detail-card";
import { PreferencesPanel } from "@/components/matching/preferences-panel";
import { EmptyState } from "@/components/shared/empty-state";
import { PageHeader } from "@/components/shared/page-header";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/client";
import {
  analyzeSingleJob,
  fetchMatchAnalyses,
  fetchMatchingPreferences,
  runJobMatching,
  updateMatchingPreferences,
  type JobMatchAnalysis,
  type MatchingPreferences,
  type MatchingPreferencesPayload,
} from "@/lib/api/matching";

export default function JobMatchesPage() {
  const [analyses, setAnalyses] = React.useState<JobMatchAnalysis[]>([]);
  const [preferences, setPreferences] = React.useState<MatchingPreferences | null>(null);
  const [selectedId, setSelectedId] = React.useState<string | null>(null);
  const [showPreferences, setShowPreferences] = React.useState(false);
  const [applyPreferences, setApplyPreferences] = React.useState(false);
  const [sortBy, setSortBy] = React.useState<"score_desc" | "score_asc" | "recent">("score_desc");

  const [loading, setLoading] = React.useState(true);
  const [running, setRunning] = React.useState(false);
  const [savingPrefs, setSavingPrefs] = React.useState(false);
  const [reanalyzingJobId, setReanalyzingJobId] = React.useState<string | null>(null);

  const [banner, setBanner] = React.useState<{
    type: "success" | "error";
    title: string;
    message: string;
  } | null>(null);

  const loadData = React.useCallback(async () => {
    const [loadedAnalyses, loadedPrefs] = await Promise.all([
      fetchMatchAnalyses({ applyPreferences, sortBy }),
      fetchMatchingPreferences(),
    ]);
    setAnalyses(loadedAnalyses);
    setPreferences(loadedPrefs);
    setSelectedId((prev) => {
      if (prev && loadedAnalyses.some((item) => item.id === prev)) return prev;
      return loadedAnalyses[0]?.id ?? null;
    });
  }, [applyPreferences, sortBy]);

  React.useEffect(() => {
    let active = true;

    Promise.all([
      fetchMatchAnalyses({ applyPreferences, sortBy }),
      fetchMatchingPreferences(),
    ])
      .then(([loadedAnalyses, loadedPrefs]) => {
        if (!active) return;
        setAnalyses(loadedAnalyses);
        setPreferences(loadedPrefs);
        setSelectedId((prev) => {
          if (prev && loadedAnalyses.some((item) => item.id === prev)) return prev;
          return loadedAnalyses[0]?.id ?? null;
        });
      })
      .catch((err) => {
        if (!active) return;
        setBanner({
          type: "error",
          title: "Unable to load match analyses",
          message: err instanceof ApiError ? err.message : "Failed to load job matching data.",
        });
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [applyPreferences, sortBy]);

  const handleRunMatching = async (forceReanalyze = false) => {
    setBanner(null);
    setRunning(true);
    try {
      const res = await runJobMatching(forceReanalyze);
      await loadData();
      setBanner({
        type: res.failed_count > 0 && res.analyzed_count === 0 ? "error" : "success",
        title: "Job match analysis complete",
        message: `Analyzed ${res.analyzed_count} job(s) against Master Resume v${res.master_resume_version_number} (${res.skipped_existing_count} cached skipped${res.failed_count > 0 ? `, ${res.failed_count} failed` : ""}).`,
      });
    } catch (err) {
      setBanner({
        type: "error",
        title: "Matching could not run",
        message:
          err instanceof ApiError
            ? err.message
            : "Ensure you have uploaded a master resume and discovered jobs.",
      });
    } finally {
      setRunning(false);
    }
  };

  const handleSavePreferences = async (payload: MatchingPreferencesPayload) => {
    setBanner(null);
    setSavingPrefs(true);
    try {
      const updated = await updateMatchingPreferences(payload);
      setPreferences(updated);
      await loadData();
      setShowPreferences(false);
      setBanner({
        type: "success",
        title: "Preferences saved",
        message: "Filtering preferences updated and applied to match results.",
      });
    } catch (err) {
      setBanner({
        type: "error",
        title: "Failed to save preferences",
        message: err instanceof ApiError ? err.message : "Unable to update preferences.",
      });
    } finally {
      setSavingPrefs(false);
    }
  };

  const handleReanalyzeSingle = async (jobId: string) => {
    setBanner(null);
    setReanalyzingJobId(jobId);
    try {
      const updated = await analyzeSingleJob(jobId, true);
      setAnalyses((prev) => prev.map((a) => (a.job_id === jobId ? updated : a)));
      setSelectedId(updated.id);
      setBanner({
        type: "success",
        title: "Analysis refreshed",
        message: `Updated match score (${updated.overall_score}%) for ${updated.job.title}.`,
      });
    } catch (err) {
      setBanner({
        type: "error",
        title: "Re-analysis failed",
        message: err instanceof ApiError ? err.message : "Unable to re-analyze job.",
      });
    } finally {
      setReanalyzingJobId(null);
    }
  };

  const selectedItem = analyses.find((a) => a.id === selectedId) ?? analyses[0] ?? null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Job Match Analysis"
        description="Compare your verified master resume against discovered jobs with evidence-only scoring."
        badge={<Badge variant="secondary">{analyses.length} analyzed</Badge>}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setShowPreferences((p) => !p)}
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              <span>Preferences</span>
            </Button>

            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={running}
              onClick={() => void handleRunMatching(true)}
            >
              <RefreshCw className={`h-3.5 w-3.5 ${running ? "animate-spin" : ""}`} />
              <span>Re-analyze All</span>
            </Button>

            <Button
              type="button"
              size="sm"
              disabled={running}
              onClick={() => void handleRunMatching(false)}
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span>{running ? "Analyzing..." : "Run AI Matching"}</span>
            </Button>
          </div>
        }
      />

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

      {showPreferences && preferences ? (
        <PreferencesPanel
          key={preferences.updated_at}
          preferences={preferences}
          saving={savingPrefs}
          onSave={handleSavePreferences}
          onClose={() => setShowPreferences(false)}
        />
      ) : null}

      {/* Filter & Sort Toolbar */}
      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-3 p-4">
          <label className="inline-flex items-center gap-2 text-sm text-foreground cursor-pointer">
            <input
              type="checkbox"
              checked={applyPreferences}
              onChange={(e) => setApplyPreferences(e.target.checked)}
              className="rounded border-border"
            />
            <span>Hide jobs filtered out by my preferences</span>
          </label>

          <select
            aria-label="Sort match analyses"
            value={sortBy}
            onChange={(e) =>
              setSortBy(e.target.value as "score_desc" | "score_asc" | "recent")
            }
            className="flex h-9 rounded-md border border-input bg-background px-3 py-1 text-sm shadow-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <option value="score_desc">Highest Compatibility Score</option>
            <option value="score_asc">Lowest Compatibility Score</option>
            <option value="recent">Most Recently Analyzed</option>
          </select>
        </CardContent>
      </Card>

      {loading ? (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="space-y-3 lg:col-span-5">
            <Skeleton className="h-32 rounded-xl" />
            <Skeleton className="h-32 rounded-xl" />
          </div>
          <Skeleton className="h-96 rounded-xl lg:col-span-7" />
        </div>
      ) : analyses.length === 0 ? (
        <EmptyState
          icon={Sparkles}
          title="No match analyses stored yet"
          description="Upload your master resume, discover jobs from your configured sources, then click 'Run AI Matching' to generate structured compatibility reports."
          phaseLabel="Phase 6 AI Matching"
          action={
            <div className="flex flex-wrap justify-center gap-2">
              <Button
                type="button"
                size="sm"
                disabled={running}
                onClick={() => void handleRunMatching(false)}
              >
                <Sparkles className="h-3.5 w-3.5" />
                <span>Run AI Matching</span>
              </Button>
              <Button asChild variant="outline" size="sm">
                <Link href="/resumes">
                  <FileText className="h-3.5 w-3.5" />
                  <span>Master Resume</span>
                </Link>
              </Button>
              <Button asChild variant="outline" size="sm">
                <Link href="/jobs">
                  <Compass className="h-3.5 w-3.5" />
                  <span>Job Discovery</span>
                </Link>
              </Button>
            </div>
          }
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Analysis List */}
          <div className="space-y-3 lg:col-span-5">
            {analyses.map((item) => {
              const selected = selectedItem?.id === item.id;
              return (
                <Card
                  key={item.id}
                  onClick={() => setSelectedId(item.id)}
                  className={`cursor-pointer transition-colors ${
                    selected ? "border-primary bg-accent/20" : "hover:border-primary/40"
                  }`}
                >
                  <CardContent className="space-y-2.5 p-4">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-semibold text-foreground">{item.job.title}</h3>
                        <p className="mt-0.5 flex items-center gap-1 text-xs text-muted-foreground">
                          <Building2 className="h-3.5 w-3.5 text-primary" />
                          <span>{item.job.company_name}</span>
                        </p>
                      </div>
                      <Badge
                        variant={
                          item.overall_score >= 75
                            ? "success"
                            : item.overall_score >= 50
                              ? "warning"
                              : "destructive"
                        }
                      >
                        {item.overall_score}%
                      </Badge>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                      {item.job.location ? (
                        <span className="inline-flex items-center gap-1">
                          <MapPin className="h-3 w-3" />
                          {item.job.location}
                        </span>
                      ) : null}
                      <span>
                        {item.analysis.technical_skills_match.matched_skills.length} matched ·{" "}
                        {item.analysis.missing_required_skills.length} missing
                      </span>
                    </div>

                    {!item.preference_fit.matches_preferences ? (
                      <Badge variant="warning" className="text-[11px]">
                        Outside active preferences
                      </Badge>
                    ) : null}
                  </CardContent>
                </Card>
              );
            })}
          </div>

          {/* Detail Card */}
          <div className="lg:col-span-7">
            <MatchDetailCard
              item={selectedItem}
              reanalyzing={reanalyzingJobId === selectedItem?.job_id}
              onReanalyze={(jobId) => void handleReanalyzeSingle(jobId)}
            />
          </div>
        </div>
      )}
    </div>
  );
}
