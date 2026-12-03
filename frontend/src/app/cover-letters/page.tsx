"use client";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { AlertCircle, Compass, FileText } from "lucide-react";

import { CoverLetterWorkspace } from "@/components/cover-letter/cover-letter-workspace";
import { EmptyState } from "@/components/shared/empty-state";
import { PageHeader } from "@/components/shared/page-header";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/client";
import { fetchCoverLetters, type CoverLetterListItem } from "@/lib/api/cover-letters";
import { fetchDiscoveredJobs, type DiscoveredJob } from "@/lib/api/jobs";

function CoverLettersContent() {
  const searchParams = useSearchParams();
  const requestedJobId = searchParams.get("jobId");

  const [jobs, setJobs] = React.useState<DiscoveredJob[]>([]);
  const [letterList, setLetterList] = React.useState<CoverLetterListItem[]>([]);
  const [selectedJobId, setSelectedJobId] = React.useState<string>("");
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const refreshList = React.useCallback(() => {
    fetchCoverLetters()
      .then((rows) => setLetterList(rows))
      .catch(() => {
        /* non-fatal */
      });
  }, []);

  React.useEffect(() => {
    let cancelled = false;

    Promise.all([
      fetchDiscoveredJobs({ page_size: 100, sort_by: "discovered_at", sort_order: "desc" }),
      fetchCoverLetters().catch(() => [] as CoverLetterListItem[]),
    ])
      .then(([jobsRes, letters]) => {
        if (cancelled) return;
        setJobs(jobsRes.items);
        setLetterList(letters);

        const initial =
          requestedJobId && jobsRes.items.some((j) => j.id === requestedJobId)
            ? requestedJobId
            : letters[0]?.job.id ?? jobsRes.items[0]?.id ?? "";

        if (initial) setSelectedJobId(initial);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : "Failed to load discovered jobs.");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [requestedJobId]);

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-20 w-full rounded-xl" />
        <Skeleton className="h-96 w-full rounded-xl" />
      </div>
    );
  }

  if (jobs.length === 0) {
    return (
      <div className="space-y-6">
        <PageHeader
          badge={<Badge variant="secondary">Phase 8 · AI Cover Letters</Badge>}
          title="Cover Letters"
          description="Draft personalized, tone-customized cover letters grounded in your verified profile and Master Resume."
        />
        <EmptyState
          icon={Compass}
          title="No discovered jobs yet"
          description="Discover jobs first or open any job in Job Discovery to generate a tailored cover letter."
          action={
            <Button asChild>
              <Link href="/jobs">Go to Job Discovery</Link>
            </Button>
          }
        />
      </div>
    );
  }

  const draftedJobIds = new Set(letterList.map((item) => item.job.id));

  return (
    <div className="space-y-6">
      <PageHeader
        badge={<Badge variant="secondary">Phase 8 · AI Cover Letters</Badge>}
        title="Cover Letters"
        description="Generate, tone-customize, edit, regenerate, preview, and download PDF & DOCX cover letters linked to each job."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button asChild variant="outline" size="sm">
              <Link href="/resumes">
                <FileText className="h-4 w-4" />
                <span>Master Resume</span>
              </Link>
            </Button>
            <Button asChild variant="outline" size="sm">
              <Link href="/jobs">
                <Compass className="h-4 w-4" />
                <span>Job Discovery</span>
              </Link>
            </Button>
          </div>
        }
      />

      {error ? (
        <Alert variant="destructive">
          <AlertCircle className="h-4 w-4" />
          <AlertTitle>Error</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">Select Target Job</CardTitle>
          <CardDescription>
            Choose a discovered job to draft or refine its cover letter.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-2">
          <Label htmlFor="cover-letter-job-select">Target Role</Label>
          <select
            id="cover-letter-job-select"
            value={selectedJobId}
            onChange={(e) => setSelectedJobId(e.target.value)}
            className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            {jobs.map((job) => (
              <option key={job.id} value={job.id}>
                {job.title} — {job.company_name}
                {draftedJobIds.has(job.id) ? " ✓ Drafted" : ""}
              </option>
            ))}
          </select>
        </CardContent>
      </Card>

      {selectedJobId ? (
        <CoverLetterWorkspace key={selectedJobId} jobId={selectedJobId} onUpdated={refreshList} />
      ) : null}
    </div>
  );
}

export default function CoverLettersPage() {
  return (
    <React.Suspense
      fallback={
        <div className="space-y-6">
          <Skeleton className="h-20 w-full rounded-xl" />
          <Skeleton className="h-96 w-full rounded-xl" />
        </div>
      }
    >
      <CoverLettersContent />
    </React.Suspense>
  );
}
