"use client";

import * as React from "react";
import Link from "next/link";
import {
  Activity,
  AlertCircle,
  Building2,
  Calendar,
  CheckCircle2,
  Compass,
  ExternalLink,
  Globe,
  MapPin,
  Plus,
  RefreshCw,
  Search,
} from "lucide-react";

import { JobDetailPanel } from "@/components/jobs/job-detail-panel";
import { ScanLogsPanel } from "@/components/jobs/scan-logs-panel";
import { EmptyState } from "@/components/shared/empty-state";
import { PageHeader } from "@/components/shared/page-header";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/client";
import { createJobSource, fetchJobSources } from "@/lib/api/job-sources";
import {
  fetchDiscoveredJobs,
  fetchJobScanLogs,
  triggerJobDiscoveryScan,
  type DiscoveredJob,
  type JobListResponse,
  type JobQueryParams,
  type JobScanLog,
} from "@/lib/api/jobs";

export default function JobDiscoveryPage() {
  const [data, setData] = React.useState<JobListResponse | null>(null);
  const [scanLogs, setScanLogs] = React.useState<JobScanLog[]>([]);
  const [hasConfiguredSources, setHasConfiguredSources] = React.useState<boolean>(true);
  const [selectedJobId, setSelectedJobId] = React.useState<string | null>(null);
  const [showLogs, setShowLogs] = React.useState(false);

  const [searchInput, setSearchInput] = React.useState("");
  const [sourceFilter, setSourceFilter] = React.useState("");
  const [employmentFilter, setEmploymentFilter] = React.useState("");
  const [locationFilter, setLocationFilter] = React.useState("");
  const [sortOption, setSortOption] = React.useState<string>("discovered_at:desc");
  const [page, setPage] = React.useState(1);

  const [loading, setLoading] = React.useState(true);
  const [scanning, setScanning] = React.useState(false);
  const [seedingSource, setSeedingSource] = React.useState(false);
  const [banner, setBanner] = React.useState<{
    type: "success" | "error";
    title: string;
    message: string;
  } | null>(null);

  const buildQueryParams = React.useCallback(
    (overridePage?: number): JobQueryParams => {
      const [sortBy, sortOrder] = sortOption.split(":") as [
        "discovered_at" | "title" | "company_name",
        "asc" | "desc",
      ];
      return {
        q: searchInput,
        source_name: sourceFilter,
        employment_type: employmentFilter,
        location: locationFilter,
        sort_by: sortBy,
        sort_order: sortOrder,
        page: overridePage ?? page,
        page_size: 12,
      };
    },
    [searchInput, sourceFilter, employmentFilter, locationFilter, sortOption, page]
  );

  const loadWorkspace = React.useCallback(
    async (overridePage?: number) => {
      const [jobsRes, logsRes, sourcesRes] = await Promise.all([
        fetchDiscoveredJobs(buildQueryParams(overridePage)),
        fetchJobScanLogs(),
        fetchJobSources(),
      ]);
      setData(jobsRes);
      setScanLogs(logsRes);
      setHasConfiguredSources(sourcesRes.length > 0);
      setSelectedJobId((prev) => {
        if (prev && jobsRes.items.some((item) => item.id === prev)) return prev;
        return jobsRes.items[0]?.id ?? null;
      });
    },
    [buildQueryParams]
  );

  React.useEffect(() => {
    let active = true;

    Promise.all([
      fetchDiscoveredJobs(buildQueryParams()),
      fetchJobScanLogs(),
      fetchJobSources(),
    ])
      .then(([jobsRes, logsRes, sourcesRes]) => {
        if (!active) return;
        setData(jobsRes);
        setScanLogs(logsRes);
        setHasConfiguredSources(sourcesRes.length > 0);
        setSelectedJobId((prev) => {
          if (prev && jobsRes.items.some((item) => item.id === prev)) return prev;
          return jobsRes.items[0]?.id ?? null;
        });
      })
      .catch((err) => {
        if (!active) return;
        setBanner({
          type: "error",
          title: "Failed to load discovered jobs",
          message: err instanceof ApiError ? err.message : "Unable to load jobs.",
        });
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [buildQueryParams]);

  const handleRunScan = async () => {
    setBanner(null);
    setScanning(true);
    try {
      const res = await triggerJobDiscoveryScan("sync");
      await loadWorkspace(1);
      setPage(1);

      const totalCreated = res.logs.reduce((acc, log) => acc + log.jobs_created, 0);
      const totalConsolidated = res.logs.reduce((acc, log) => acc + log.jobs_consolidated, 0);
      const failedCount = res.logs.filter((log) => log.status !== "success").length;

      if (res.logs.length === 0) {
        setBanner({
          type: "error",
          title: "No enabled job sources",
          message: "Enable or add at least one job source before running a discovery scan.",
        });
      } else {
        setBanner({
          type: failedCount === res.logs.length ? "error" : "success",
          title: "Discovery scan complete",
          message: `Scanned ${res.logs.length} source(s): ${totalCreated} new jobs added, ${totalConsolidated} duplicate(s) consolidated${failedCount > 0 ? `, ${failedCount} source(s) failed (see Scan Logs)` : ""}.`,
        });
      }
    } catch (err) {
      setBanner({
        type: "error",
        title: "Scan failed",
        message: err instanceof ApiError ? err.message : "Unable to run discovery scan.",
      });
    } finally {
      setScanning(false);
    }
  };

  const handleConnectFreeRemotive = async () => {
    setBanner(null);
    setSeedingSource(true);
    try {
      await createJobSource({
        name: "Remotive Remote Jobs API",
        url: "https://remotive.com/api/remote-jobs?limit=20",
        source_type: "job_website",
        monitoring_interval_minutes: 60,
        is_enabled: true,
      });
      setHasConfiguredSources(true);
      await handleRunScan();
    } catch (err) {
      setBanner({
        type: "error",
        title: "Failed to add Remotive source",
        message: err instanceof ApiError ? err.message : "Unable to add Remotive API source.",
      });
    } finally {
      setSeedingSource(false);
    }
  };

  const items = data?.items ?? [];
  const selectedJob: DiscoveredJob | null =
    items.find((j) => j.id === selectedJobId) ?? items[0] ?? null;

  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Job Discovery"
        description="Search, filter, and inspect real job openings collected from your configured sources."
        badge={<Badge variant="secondary">{data?.total ?? 0} jobs</Badge>}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setShowLogs((prev) => !prev)}
            >
              <Activity className="h-3.5 w-3.5" />
              <span>{showLogs ? "Hide Scan Logs" : `Scan Logs (${scanLogs.length})`}</span>
            </Button>

            <Button asChild variant="outline" size="sm">
              <Link href="/sources">
                <Globe className="h-3.5 w-3.5" />
                <span>Manage Sources</span>
              </Link>
            </Button>

            <Button
              type="button"
              size="sm"
              disabled={scanning}
              onClick={() => void handleRunScan()}
            >
              <RefreshCw className={`h-3.5 w-3.5 ${scanning ? "animate-spin" : ""}`} />
              <span>{scanning ? "Scanning..." : "Scan Sources Now"}</span>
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

      {showLogs ? <ScanLogsPanel logs={scanLogs} /> : null}

      {/* Search, Sort & Filter Controls */}
      <Card>
        <CardContent className="grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-5">
          <div className="relative lg:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              value={searchInput}
              onChange={(e) => {
                setSearchInput(e.target.value);
                setPage(1);
              }}
              placeholder="Search title, company, skill, or description..."
              className="pl-9"
            />
          </div>

          <select
            aria-label="Filter by source"
            value={sourceFilter}
            onChange={(e) => {
              setSourceFilter(e.target.value);
              setPage(1);
            }}
            className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm shadow-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <option value="">All Sources</option>
            {(data?.available_sources ?? []).map((src) => (
              <option key={src} value={src}>
                {src}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by employment type"
            value={employmentFilter}
            onChange={(e) => {
              setEmploymentFilter(e.target.value);
              setPage(1);
            }}
            className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm shadow-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <option value="">All Employment Types</option>
            {(data?.available_employment_types ?? []).map((type) => (
              <option key={type} value={type}>
                {type}
              </option>
            ))}
          </select>

          <div className="flex gap-2">
            <Input
              aria-label="Filter by location"
              value={locationFilter}
              onChange={(e) => {
                setLocationFilter(e.target.value);
                setPage(1);
              }}
              placeholder="Location (e.g. Remote)"
            />
            <select
              aria-label="Sort jobs"
              value={sortOption}
              onChange={(e) => {
                setSortOption(e.target.value);
                setPage(1);
              }}
              className="flex h-9 rounded-md border border-input bg-background px-2 py-1 text-xs shadow-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <option value="discovered_at:desc">Newest</option>
              <option value="discovered_at:asc">Oldest</option>
              <option value="title:asc">Title A–Z</option>
              <option value="company_name:asc">Company A–Z</option>
            </select>
          </div>
        </CardContent>
      </Card>

      {/* Main Content */}
      {loading ? (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="space-y-3 lg:col-span-5">
            <Skeleton className="h-36 rounded-xl" />
            <Skeleton className="h-36 rounded-xl" />
          </div>
          <Skeleton className="h-96 rounded-xl lg:col-span-7" />
        </div>
      ) : items.length === 0 ? (
        <EmptyState
          icon={Compass}
          title={
            hasConfiguredSources
              ? "No matching job listings yet"
              : "Connect a real job source to start discovering openings"
          }
          description={
            hasConfiguredSources
              ? "Click 'Scan Sources Now' to collect jobs from your enabled sources, or clear active search filters."
              : "Add your own RSS feed, ATS board, or connect the free official Remotive Remote Jobs API in one click."
          }
          phaseLabel="Phase 5 Job Discovery"
          action={
            <div className="flex flex-wrap justify-center gap-2">
              {!hasConfiguredSources ? (
                <Button
                  type="button"
                  size="sm"
                  disabled={seedingSource || scanning}
                  onClick={() => void handleConnectFreeRemotive()}
                >
                  <Plus className="h-3.5 w-3.5" />
                  <span>
                    {seedingSource ? "Connecting & Scanning..." : "Connect Free Remotive API & Scan"}
                  </span>
                </Button>
              ) : (
                <Button
                  type="button"
                  size="sm"
                  disabled={scanning}
                  onClick={() => void handleRunScan()}
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  <span>Scan Sources Now</span>
                </Button>
              )}

              <Button asChild variant="outline" size="sm">
                <Link href="/sources">Configure Sources</Link>
              </Button>
            </div>
          }
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Job Cards List */}
          <div className="space-y-3 lg:col-span-5">
            {items.map((job) => {
              const isSelected = selectedJob?.id === job.id;
              return (
                <Card
                  key={job.id}
                  onClick={() => setSelectedJobId(job.id)}
                  className={`cursor-pointer transition-colors ${
                    isSelected ? "border-primary bg-accent/20" : "hover:border-primary/40"
                  }`}
                >
                  <CardContent className="space-y-2.5 p-4">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-semibold leading-snug text-foreground">
                          {job.title}
                        </h3>
                        <p className="mt-0.5 flex items-center gap-1 text-xs font-medium text-muted-foreground">
                          <Building2 className="h-3.5 w-3.5 text-primary" />
                          <span>{job.company_name}</span>
                        </p>
                      </div>
                      <a
                        href={job.application_url}
                        target="_blank"
                        rel="noreferrer"
                        onClick={(e) => e.stopPropagation()}
                        className="rounded-md p-1.5 text-muted-foreground hover:bg-secondary hover:text-foreground"
                        aria-label={`Open application link for ${job.title}`}
                      >
                        <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                    </div>

                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
                      {job.location ? (
                        <span className="inline-flex items-center gap-1">
                          <MapPin className="h-3 w-3" />
                          {job.location}
                        </span>
                      ) : null}
                      <span className="inline-flex items-center gap-1">
                        <Calendar className="h-3 w-3" />
                        {new Date(job.discovered_at).toLocaleDateString()}
                      </span>
                    </div>

                    <p className="line-clamp-2 text-xs text-muted-foreground">{job.description}</p>

                    <div className="flex flex-wrap items-center gap-1.5 pt-1">
                      <Badge variant="secondary" className="text-[11px]">
                        {job.primary_source_name}
                      </Badge>
                      {job.source_references.length > 1 ? (
                        <Badge variant="outline" className="text-[11px]">
                          +{job.source_references.length - 1} source(s)
                        </Badge>
                      ) : null}
                      {job.employment_type ? (
                        <Badge variant="outline" className="text-[11px]">
                          {job.employment_type}
                        </Badge>
                      ) : null}
                    </div>
                  </CardContent>
                </Card>
              );
            })}

            {totalPages > 1 ? (
              <div className="flex items-center justify-between pt-2 text-xs text-muted-foreground">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  Previous
                </Button>
                <span>
                  Page {page} of {totalPages}
                </span>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                >
                  Next
                </Button>
              </div>
            ) : null}
          </div>

          {/* Selected Job Detail */}
          <div className="lg:col-span-7">
            <JobDetailPanel job={selectedJob} />
          </div>
        </div>
      )}
    </div>
  );
}
