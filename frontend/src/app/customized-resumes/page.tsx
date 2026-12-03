"use client";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  AlertCircle,
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  Compass,
  Download,
  Eye,
  FileText,
  History,
  Pencil,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Wand2,
} from "lucide-react";

import { ResumeEditor } from "@/components/resume/resume-editor";
import { ResumePreview } from "@/components/resume/resume-preview";
import { EmptyState } from "@/components/shared/empty-state";
import { PageHeader } from "@/components/shared/page-header";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/client";
import {
  fetchCustomizedResumeByJob,
  fetchCustomizedResumes,
  generateCustomizedResume,
  getCustomizedDownloadUrl,
  regenerateCustomizedSection,
  restoreCustomizedVersion,
  saveCustomizedResumeEdits,
  type CustomizedResumeDetailResponse,
  type CustomizedResumeListItem,
  type CustomizedTemplateName,
  type RegeneratableSection,
} from "@/lib/api/customized-resumes";
import { fetchDiscoveredJobs, type DiscoveredJob } from "@/lib/api/jobs";
import type { StructuredResumeData } from "@/lib/api/master-resume";

const SECTION_LABELS: Record<string, string> = {
  professional_summary: "Professional Summary",
  skills: "Skills & Technologies",
  work_experience: "Work Experience",
  internships: "Internships",
  projects: "Projects",
  education: "Education",
  certifications: "Certifications",
  achievements: "Achievements",
};

const REGENERATABLE_SECTIONS: Array<{ key: RegeneratableSection; label: string }> = [
  { key: "professional_summary", label: "Summary" },
  { key: "skills", label: "Skills" },
  { key: "work_experience", label: "Experience" },
  { key: "internships", label: "Internships" },
  { key: "projects", label: "Projects" },
];

type WorkspaceTab = "preview" | "edit" | "history";

function formatDateTime(value: string): string {
  try {
    return new Date(value).toLocaleString();
  } catch {
    return value;
  }
}

function CustomizedResumesContent() {
  const searchParams = useSearchParams();
  const requestedJobId = searchParams.get("jobId");

  const [jobs, setJobs] = React.useState<DiscoveredJob[]>([]);
  const [tailoredList, setTailoredList] = React.useState<CustomizedResumeListItem[]>([]);
  const [selectedJobId, setSelectedJobId] = React.useState<string>("");
  const [detail, setDetail] = React.useState<CustomizedResumeDetailResponse | null>(null);

  const [templateName, setTemplateName] = React.useState<CustomizedTemplateName>("ats_classic");
  const [draftData, setDraftData] = React.useState<StructuredResumeData | null>(null);
  const [draftSectionOrder, setDraftSectionOrder] = React.useState<string[]>([]);
  const [regenInstructions, setRegenInstructions] = React.useState("");

  const [activeTab, setActiveTab] = React.useState<WorkspaceTab>("preview");
  const [loadingList, setLoadingList] = React.useState(true);
  const [loadingDetail, setLoadingDetail] = React.useState(false);
  const [generating, setGenerating] = React.useState(false);
  const [regeneratingSection, setRegeneratingSection] =
    React.useState<RegeneratableSection | null>(null);
  const [saving, setSaving] = React.useState(false);
  const [restoringId, setRestoringId] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const applyDetailResponse = React.useCallback((res: CustomizedResumeDetailResponse) => {
    setDetail(res);
    if (res.active_version) {
      setDraftData(res.active_version.structured_data);
      setDraftSectionOrder(res.active_version.section_order);
      setTemplateName(res.active_version.template_name);
    } else {
      setDraftData(null);
      setDraftSectionOrder([]);
    }
  }, []);

  const refreshTailoredList = React.useCallback(() => {
    fetchCustomizedResumes()
      .then((rows) => setTailoredList(rows))
      .catch(() => {
        /* non-fatal */
      });
  }, []);

  React.useEffect(() => {
    let cancelled = false;

    Promise.all([
      fetchDiscoveredJobs({ page_size: 100, sort_by: "discovered_at", sort_order: "desc" }),
      fetchCustomizedResumes().catch(() => [] as CustomizedResumeListItem[]),
    ])
      .then(([jobsRes, tailoredRows]) => {
        if (cancelled) return;
        setJobs(jobsRes.items);
        setTailoredList(tailoredRows);

        const initialJobId =
          requestedJobId && jobsRes.items.some((j) => j.id === requestedJobId)
            ? requestedJobId
            : tailoredRows[0]?.job.id ?? jobsRes.items[0]?.id ?? "";

        if (initialJobId) {
          setSelectedJobId(initialJobId);
        }
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof ApiError ? err.message : "Failed to load discovered jobs.");
      })
      .finally(() => {
        if (!cancelled) setLoadingList(false);
      });

    return () => {
      cancelled = true;
    };
  }, [requestedJobId]);

  React.useEffect(() => {
    if (!selectedJobId) return;
    let cancelled = false;

    Promise.resolve()
      .then(() => {
        if (cancelled) return null;
        setLoadingDetail(true);
        setError(null);
        return fetchCustomizedResumeByJob(selectedJobId);
      })
      .then((res) => {
        if (cancelled || !res) return;
        applyDetailResponse(res);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof ApiError ? err.message : "Failed to load customized resume.");
      })
      .finally(() => {
        if (!cancelled) setLoadingDetail(false);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedJobId, applyDetailResponse]);

  async function handleGenerate() {
    if (!selectedJobId) return;
    setGenerating(true);
    setError(null);
    setNotice(null);

    try {
      const res = await generateCustomizedResume({
        job_id: selectedJobId,
        template_name: templateName,
      });
      applyDetailResponse(res);
      refreshTailoredList();
      setNotice(
        `Generated v${res.active_version?.version_number ?? 1} tailored for ${res.job.title} using verified Master Resume facts.`,
      );
      setActiveTab("preview");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to generate customized resume.");
    } finally {
      setGenerating(false);
    }
  }

  async function handleRegenerateSection(section: RegeneratableSection) {
    if (!detail?.customized_resume_id) return;
    setRegeneratingSection(section);
    setError(null);
    setNotice(null);

    try {
      const res = await regenerateCustomizedSection(detail.customized_resume_id, {
        section,
        instructions: regenInstructions.trim() || undefined,
      });
      applyDetailResponse(res);
      refreshTailoredList();
      setNotice(`Regenerated ${section.replaceAll("_", " ")} (v${res.active_version?.version_number ?? ""}).`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to regenerate section.");
    } finally {
      setRegeneratingSection(null);
    }
  }

  async function handleSaveEdits(changeNote: string) {
    if (!detail?.customized_resume_id || !draftData) return;
    setSaving(true);
    setError(null);
    setNotice(null);

    try {
      const res = await saveCustomizedResumeEdits(detail.customized_resume_id, {
        structured_data: draftData,
        section_order: draftSectionOrder,
        template_name: templateName,
        change_note: changeNote || "Manual edit to customized resume",
      });
      applyDetailResponse(res);
      refreshTailoredList();
      setNotice(
        `Saved manual edits as v${res.active_version?.version_number ?? ""} (factual checks enforced against Master Resume).`,
      );
      setActiveTab("preview");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save customized resume edits.");
    } finally {
      setSaving(false);
    }
  }

  async function handleRestoreVersion(versionId: string) {
    if (!detail?.customized_resume_id) return;
    setRestoringId(versionId);
    setError(null);
    setNotice(null);

    try {
      const res = await restoreCustomizedVersion(detail.customized_resume_id, versionId);
      applyDetailResponse(res);
      refreshTailoredList();
      setNotice(`Restored version v${res.active_version?.version_number ?? ""}.`);
      setActiveTab("preview");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to restore version.");
    } finally {
      setRestoringId(null);
    }
  }

  function moveSection(index: number, delta: -1 | 1) {
    const nextIndex = index + delta;
    if (nextIndex < 0 || nextIndex >= draftSectionOrder.length) return;
    const copy = [...draftSectionOrder];
    const [moved] = copy.splice(index, 1);
    copy.splice(nextIndex, 0, moved);
    setDraftSectionOrder(copy);
  }

  if (loadingList) {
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
          badge={<Badge variant="secondary">Phase 7 · AI Customization</Badge>}
          title="Tailored Resumes"
          description="Generate ATS-friendly PDF and DOCX resumes tailored to a discovered job without altering your Master Resume facts."
        />
        <EmptyState
          icon={Compass}
          title="No discovered jobs yet"
          description="Discover jobs from your configured sources first, then generate job-specific customized resumes here."
          action={
            <Button asChild>
              <Link href="/jobs">Go to Job Discovery</Link>
            </Button>
          }
        />
      </div>
    );
  }

  const activeVersion = detail?.active_version ?? null;
  const tailoredJobIds = new Set(tailoredList.map((item) => item.job.id));

  return (
    <div className="space-y-6">
      <PageHeader
        badge={<Badge variant="secondary">Phase 7 · AI Customization</Badge>}
        title="Tailored Resumes"
        description="Reorganize, emphasize, and export ATS-friendly PDF & DOCX resumes tailored for each target role — strictly grounded in your Master Resume."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button asChild variant="outline" size="sm">
              <Link href="/resumes">
                <FileText className="h-4 w-4" />
                <span>Master Resume</span>
              </Link>
            </Button>
            {activeVersion ? (
              <>
                <Button asChild variant="outline" size="sm">
                  <a href={getCustomizedDownloadUrl(activeVersion.id, "pdf")}>
                    <Download className="h-4 w-4" />
                    <span>Download PDF</span>
                  </a>
                </Button>
                <Button asChild size="sm">
                  <a href={getCustomizedDownloadUrl(activeVersion.id, "docx")}>
                    <Download className="h-4 w-4" />
                    <span>Download DOCX</span>
                  </a>
                </Button>
              </>
            ) : null}
          </div>
        }
      />

      {error ? (
        <Alert variant="destructive">
          <AlertCircle className="h-4 w-4" />
          <AlertTitle>Customization notice</AlertTitle>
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

      {/* Job Selection & Generation Controls */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Target Job &amp; ATS Template</CardTitle>
          <CardDescription>
            Select a discovered job to tailor your Master Resume. All facts, GPA, dates, and certifications stay verified.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 md:grid-cols-12">
          <div className="space-y-2 md:col-span-6">
            <Label htmlFor="target-job-select">Selected Job</Label>
            <select
              id="target-job-select"
              value={selectedJobId}
              onChange={(e) => {
                setNotice(null);
                setSelectedJobId(e.target.value);
              }}
              className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              {jobs.map((job) => (
                <option key={job.id} value={job.id}>
                  {job.title} — {job.company_name}
                  {tailoredJobIds.has(job.id) ? " ✓ Tailored" : ""}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-2 md:col-span-3">
            <Label htmlFor="template-select">ATS Template</Label>
            <select
              id="template-select"
              value={templateName}
              onChange={(e) => setTemplateName(e.target.value as CustomizedTemplateName)}
              className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <option value="ats_classic">Classic Serif (Single-Column ATS)</option>
              <option value="ats_modern">Modern Sans (Single-Column ATS)</option>
            </select>
          </div>

          <div className="flex items-end md:col-span-3">
            <Button
              type="button"
              onClick={handleGenerate}
              disabled={generating || !selectedJobId}
              className="w-full"
            >
              <Wand2 className="h-4 w-4" />
              <span>
                {generating
                  ? "Customizing..."
                  : activeVersion
                    ? "Re-generate Tailored"
                    : "Generate Customized"}
              </span>
            </Button>
          </div>
        </CardContent>
      </Card>

      {loadingDetail ? (
        <Skeleton className="h-80 w-full rounded-xl" />
      ) : !activeVersion || !draftData ? (
        <EmptyState
          icon={Sparkles}
          title="No customized resume generated for this job yet"
          description="Click Generate Customized above to align your verified Master Resume keywords, summary, projects, and section order to this role."
          action={
            <Button type="button" onClick={handleGenerate} disabled={generating}>
              <Wand2 className="h-4 w-4" />
              <span>{generating ? "Customizing..." : "Generate Customized Resume"}</span>
            </Button>
          }
        />
      ) : (
        <div className="space-y-6">
          {/* Keyword & Master Version Traceability Banner */}
          <div className="grid gap-4 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader className="pb-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle className="text-base">
                    {detail?.job.title} · {detail?.job.company_name}
                  </CardTitle>
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="secondary">v{activeVersion.version_number}</Badge>
                    <Badge variant="outline">
                      Master Ver: {activeVersion.master_resume_version_id.slice(0, 8)}
                    </Badge>
                    <Badge variant="outline">{activeVersion.generation_provider}</Badge>
                  </div>
                </div>
                <CardDescription>
                  Target keywords aligned from job description vs your verified Master Resume.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {activeVersion.matched_keywords.length > 0 ? (
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="mr-1 text-xs font-semibold text-muted-foreground">
                      Matched Keywords ({activeVersion.matched_keywords.length}/
                      {activeVersion.target_keywords.length}):
                    </span>
                    {activeVersion.matched_keywords.map((kw) => (
                      <Badge key={kw} variant="success">
                        {kw}
                      </Badge>
                    ))}
                  </div>
                ) : null}

                {activeVersion.ats_notes.length > 0 ? (
                  <ul className="list-disc space-y-1 pl-5 text-xs text-muted-foreground">
                    {activeVersion.ats_notes.map((note, idx) => (
                      <li key={idx}>{note}</li>
                    ))}
                  </ul>
                ) : null}
              </CardContent>
            </Card>

            {/* Section Regeneration Panel */}
            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="text-base">Regenerate Section</CardTitle>
                <CardDescription>
                  Refresh one section while keeping your other edits untouched.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <Input
                  value={regenInstructions}
                  onChange={(e) => setRegenInstructions(e.target.value)}
                  placeholder="Optional focus (e.g., highlight FastAPI latency)"
                />
                <div className="flex flex-wrap gap-1.5">
                  {REGENERATABLE_SECTIONS.map((sec) => (
                    <Button
                      key={sec.key}
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={regeneratingSection !== null}
                      onClick={() => handleRegenerateSection(sec.key)}
                    >
                      <RefreshCw
                        className={`h-3.5 w-3.5 ${regeneratingSection === sec.key ? "animate-spin" : ""}`}
                      />
                      <span>{sec.label}</span>
                    </Button>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>

          {/* Workspace Tabs */}
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant={activeTab === "preview" ? "default" : "outline"}
                size="sm"
                onClick={() => setActiveTab("preview")}
              >
                <Eye className="h-4 w-4" />
                <span>Preview</span>
              </Button>
              <Button
                type="button"
                variant={activeTab === "edit" ? "default" : "outline"}
                size="sm"
                onClick={() => setActiveTab("edit")}
              >
                <Pencil className="h-4 w-4" />
                <span>Edit &amp; Reorder</span>
              </Button>
              <Button
                type="button"
                variant={activeTab === "history" ? "default" : "outline"}
                size="sm"
                onClick={() => setActiveTab("history")}
              >
                <History className="h-4 w-4" />
                <span>Versions ({detail?.versions.length ?? 0})</span>
              </Button>
            </div>
          </div>

          {activeTab === "preview" ? (
            <ResumePreview
              data={draftData}
              sectionOrder={draftSectionOrder}
              templateName={templateName}
              previewLabel={`Previewing Customized Resume v${activeVersion.version_number} for ${detail?.job.title} (${templateName === "ats_classic" ? "ATS Classic" : "ATS Modern"})`}
            />
          ) : null}

          {activeTab === "edit" ? (
            <div className="space-y-6">
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Section Order (ATS Hierarchy)</CardTitle>
                  <CardDescription>
                    Reorder sections to put your strongest qualifications for {detail?.job.title} at the top, then click Save Changes below.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-2">
                  {draftSectionOrder.map((sec, idx) => (
                    <div
                      key={sec}
                      className="flex items-center justify-between rounded-md border border-border bg-background px-3 py-2 text-sm"
                    >
                      <span className="font-medium">
                        {idx + 1}. {SECTION_LABELS[sec] ?? sec}
                      </span>
                      <div className="flex items-center gap-1">
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          disabled={idx === 0}
                          onClick={() => moveSection(idx, -1)}
                        >
                          <ArrowUp className="h-4 w-4" />
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          disabled={idx === draftSectionOrder.length - 1}
                          onClick={() => moveSection(idx, 1)}
                        >
                          <ArrowDown className="h-4 w-4" />
                        </Button>
                      </div>
                    </div>
                  ))}
                </CardContent>
              </Card>

              <ResumeEditor
                data={draftData}
                flags={[]}
                saving={saving}
                onChangeData={setDraftData}
                onChangeFlags={() => {}}
                onSave={handleSaveEdits}
              />
            </div>
          ) : null}

          {activeTab === "history" ? (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Customized Version History</CardTitle>
                <CardDescription>
                  Every generated, regenerated, and edited snapshot linked to {detail?.job.title} and its source Master Resume version.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {detail?.versions.map((ver) => (
                  <div
                    key={ver.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border p-4"
                  >
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-sm">Version v{ver.version_number}</span>
                        {ver.is_active ? <Badge variant="success">Active</Badge> : null}
                        <Badge variant="outline">{ver.source_type}</Badge>
                        <Badge variant="secondary">{ver.template_name}</Badge>
                        <Badge variant="outline">
                          Master {ver.master_resume_version_id.slice(0, 8)}
                        </Badge>
                      </div>
                      <p className="text-xs text-muted-foreground">
                        {ver.change_note || "Customized snapshot"} · {ver.generation_provider} ({ver.model_name}) ·{" "}
                        {formatDateTime(ver.created_at)}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <Button asChild variant="outline" size="sm">
                        <a href={getCustomizedDownloadUrl(ver.id, "pdf")}>
                          <Download className="h-3.5 w-3.5" />
                          <span>PDF</span>
                        </a>
                      </Button>
                      <Button asChild variant="outline" size="sm">
                        <a href={getCustomizedDownloadUrl(ver.id, "docx")}>
                          <Download className="h-3.5 w-3.5" />
                          <span>DOCX</span>
                        </a>
                      </Button>
                      {!ver.is_active ? (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={restoringId === ver.id}
                          onClick={() => handleRestoreVersion(ver.id)}
                        >
                          <RotateCcw className="h-3.5 w-3.5" />
                          <span>{restoringId === ver.id ? "Restoring..." : "Restore"}</span>
                        </Button>
                      ) : null}
                    </div>
                  </div>
                ))}
              </CardContent>
            </Card>
          ) : null}
        </div>
      )}
    </div>
  );
}

export default function CustomizedResumesPage() {
  return (
    <React.Suspense
      fallback={
        <div className="space-y-6">
          <Skeleton className="h-20 w-full rounded-xl" />
          <Skeleton className="h-96 w-full rounded-xl" />
        </div>
      }
    >
      <CustomizedResumesContent />
    </React.Suspense>
  );
}
