"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertCircle,
  CheckCircle2,
  Download,
  Eye,
  History,
  Mail,
  Pencil,
  RefreshCw,
  RotateCcw,
  Save,
  ShieldCheck,
  Sparkles,
} from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/lib/api/client";
import {
  fetchCoverLetterByJob,
  generateCoverLetterApi,
  getCoverLetterDownloadUrl,
  regenerateCoverLetterApi,
  restoreCoverLetterVersion,
  saveCoverLetterEdits,
  type CoverLetterDetailResponse,
  type CoverLetterTone,
} from "@/lib/api/cover-letters";

const TONE_OPTIONS: Array<{ value: CoverLetterTone; label: string }> = [
  { value: "professional", label: "Professional (Formal Business)" },
  { value: "enthusiastic", label: "Enthusiastic (Mission-Driven)" },
  { value: "concise", label: "Concise (Executive Brief)" },
  { value: "technical", label: "Technical (Engineering Depth)" },
];

interface CoverLetterWorkspaceProps {
  jobId: string;
  compact?: boolean;
  onUpdated?: () => void;
}

type TabKey = "preview" | "edit" | "history";

export function CoverLetterWorkspace({
  jobId,
  compact = false,
  onUpdated,
}: CoverLetterWorkspaceProps) {
  const [detail, setDetail] = React.useState<CoverLetterDetailResponse | null>(null);
  const [tone, setTone] = React.useState<CoverLetterTone>("professional");
  const [instructions, setInstructions] = React.useState("");

  const [subjectLine, setSubjectLine] = React.useState("");
  const [salutation, setSalutation] = React.useState("");
  const [bodyText, setBodyText] = React.useState("");
  const [closing, setClosing] = React.useState("");
  const [signature, setSignature] = React.useState("");
  const [changeNote, setChangeNote] = React.useState("");

  const [activeTab, setActiveTab] = React.useState<TabKey>("preview");
  const [loading, setLoading] = React.useState(true);
  const [working, setWorking] = React.useState(false);
  const [saving, setSaving] = React.useState(false);
  const [restoringId, setRestoringId] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const syncFromResponse = React.useCallback((res: CoverLetterDetailResponse) => {
    setDetail(res);
    if (res.active_version) {
      setTone(res.active_version.tone);
      setSubjectLine(res.active_version.subject_line);
      setSalutation(res.active_version.salutation);
      setBodyText(res.active_version.body_paragraphs.join("\n\n"));
      setClosing(res.active_version.closing);
      setSignature(res.active_version.signature);
    }
  }, []);

  React.useEffect(() => {
    let cancelled = false;
    fetchCoverLetterByJob(jobId)
      .then((res) => {
        if (!cancelled) syncFromResponse(res);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : "Failed to load cover letter.");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [jobId, syncFromResponse]);

  async function handleGenerateOrRegenerate() {
    setWorking(true);
    setError(null);
    setNotice(null);

    try {
      const res = detail?.cover_letter_id
        ? await regenerateCoverLetterApi(detail.cover_letter_id, {
            tone,
            instructions: instructions.trim() || undefined,
          })
        : await generateCoverLetterApi({
            job_id: jobId,
            tone,
            instructions: instructions.trim() || undefined,
          });
      syncFromResponse(res);
      setNotice(
        `Generated ${res.active_version?.tone ?? tone} cover letter v${res.active_version?.version_number ?? 1}.`,
      );
      setActiveTab("preview");
      onUpdated?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to generate cover letter.");
    } finally {
      setWorking(false);
    }
  }

  async function handleSaveEdits(e: React.FormEvent) {
    e.preventDefault();
    if (!detail?.cover_letter_id) return;

    const paragraphs = bodyText
      .split(/\n\s*\n/)
      .map((p) => p.trim())
      .filter(Boolean);

    if (paragraphs.length === 0) {
      setError("Cover letter body must contain at least one paragraph.");
      return;
    }

    setSaving(true);
    setError(null);
    setNotice(null);

    try {
      const res = await saveCoverLetterEdits(detail.cover_letter_id, {
        tone,
        subject_line: subjectLine.trim(),
        salutation: salutation.trim(),
        body_paragraphs: paragraphs,
        closing: closing.trim(),
        signature: signature.trim(),
        change_note: changeNote.trim() || "Manual cover letter edit",
      });
      syncFromResponse(res);
      setChangeNote("");
      setNotice(`Saved manual edits as v${res.active_version?.version_number ?? ""}.`);
      setActiveTab("preview");
      onUpdated?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save cover letter edits.");
    } finally {
      setSaving(false);
    }
  }

  async function handleRestore(versionId: string) {
    if (!detail?.cover_letter_id) return;
    setRestoringId(versionId);
    setError(null);
    setNotice(null);

    try {
      const res = await restoreCoverLetterVersion(detail.cover_letter_id, versionId);
      syncFromResponse(res);
      setNotice(`Restored cover letter v${res.active_version?.version_number ?? ""}.`);
      setActiveTab("preview");
      onUpdated?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to restore version.");
    } finally {
      setRestoringId(null);
    }
  }

  if (loading) {
    return <Skeleton className="h-56 w-full rounded-xl" />;
  }

  const active = detail?.active_version ?? null;
  const candidate = detail?.candidate;
  const previewParagraphs = bodyText
    .split(/\n\s*\n/)
    .map((p) => p.trim())
    .filter(Boolean);

  return (
    <Card className={compact ? "border-primary/20 bg-muted/10" : ""}>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle className="flex items-center gap-2 text-base">
              <Mail className="h-4 w-4 text-primary" />
              <span>AI Cover Letter Generator</span>
            </CardTitle>
            <CardDescription>
              Personalized from your profile, verified Master Resume projects &amp; experience — never invents employment at {detail?.job.company_name ?? "this company"}.
            </CardDescription>
          </div>
          {active ? (
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge variant="secondary">v{active.version_number}</Badge>
              <Badge variant="outline">{active.tone}</Badge>
              <Button asChild variant="outline" size="sm">
                <a href={getCoverLetterDownloadUrl(active.id, "pdf")}>
                  <Download className="h-3.5 w-3.5" />
                  <span>PDF</span>
                </a>
              </Button>
              <Button asChild size="sm">
                <a href={getCoverLetterDownloadUrl(active.id, "docx")}>
                  <Download className="h-3.5 w-3.5" />
                  <span>DOCX</span>
                </a>
              </Button>
            </div>
          ) : null}
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {error ? (
          <Alert variant="destructive">
            <AlertCircle className="h-4 w-4" />
            <AlertTitle>Cover letter issue</AlertTitle>
            <AlertDescription>
              {error}{" "}
              {error.toLowerCase().includes("master resume") ? (
                <Link href="/resumes" className="underline font-medium">
                  Go to Master Resume
                </Link>
              ) : null}
            </AlertDescription>
          </Alert>
        ) : null}

        {notice ? (
          <Alert>
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            <AlertTitle>Ready</AlertTitle>
            <AlertDescription>{notice}</AlertDescription>
          </Alert>
        ) : null}

        {/* Generation & Tone Controls */}
        <div className="grid gap-3 sm:grid-cols-12">
          <div className="space-y-1.5 sm:col-span-4">
            <Label htmlFor={`tone-${jobId}`}>Tone</Label>
            <select
              id={`tone-${jobId}`}
              value={tone}
              onChange={(e) => setTone(e.target.value as CoverLetterTone)}
              className="flex h-9 w-full rounded-md border border-input bg-background px-2.5 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              {TONE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1.5 sm:col-span-5">
            <Label htmlFor={`instructions-${jobId}`}>Optional Emphasis</Label>
            <Input
              id={`instructions-${jobId}`}
              value={instructions}
              onChange={(e) => setInstructions(e.target.value)}
              placeholder="e.g., spotlight Ruru API latency work"
              className="h-9"
            />
          </div>

          <div className="flex items-end sm:col-span-3">
            <Button
              type="button"
              size="sm"
              onClick={handleGenerateOrRegenerate}
              disabled={working}
              className="h-9 w-full"
            >
              {active ? (
                <RefreshCw className={`h-3.5 w-3.5 ${working ? "animate-spin" : ""}`} />
              ) : (
                <Sparkles className="h-3.5 w-3.5" />
              )}
              <span>{working ? "Generating..." : active ? "Regenerate" : "Generate Letter"}</span>
            </Button>
          </div>
        </div>

        {active ? (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-2">
              <div className="flex flex-wrap gap-1.5">
                <Button
                  type="button"
                  size="sm"
                  variant={activeTab === "preview" ? "default" : "outline"}
                  onClick={() => setActiveTab("preview")}
                >
                  <Eye className="h-3.5 w-3.5" />
                  <span>Preview</span>
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant={activeTab === "edit" ? "default" : "outline"}
                  onClick={() => setActiveTab("edit")}
                >
                  <Pencil className="h-3.5 w-3.5" />
                  <span>Edit</span>
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant={activeTab === "history" ? "default" : "outline"}
                  onClick={() => setActiveTab("history")}
                >
                  <History className="h-3.5 w-3.5" />
                  <span>Versions ({detail?.versions.length ?? 0})</span>
                </Button>
              </div>

              <div className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                <span>Verified facts only</span>
              </div>
            </div>

            {activeTab === "preview" ? (
              <div className="space-y-4 rounded-lg border border-border bg-card p-5 text-sm shadow-sm">
                <div className="border-b border-border pb-3">
                  <p className="text-lg font-bold text-foreground">
                    {candidate?.full_name || signature}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {[
                      candidate?.location,
                      candidate?.phone_number,
                      candidate?.email,
                      candidate?.linkedin_url,
                      candidate?.github_url,
                    ]
                      .filter(Boolean)
                      .join(" | ")}
                  </p>
                </div>

                <div className="space-y-0.5 text-xs text-muted-foreground">
                  <p>Hiring Team — {detail?.job.company_name}</p>
                  <p>Role: {detail?.job.title}</p>
                </div>

                <p className="font-semibold text-foreground">Subject: {subjectLine}</p>
                <p className="text-foreground">{salutation}</p>

                <div className="space-y-3 leading-relaxed text-foreground/90">
                  {previewParagraphs.map((para, idx) => (
                    <p key={idx}>{para}</p>
                  ))}
                </div>

                <div className="pt-2">
                  <p className="text-foreground">{closing}</p>
                  <p className="mt-1 font-semibold text-foreground">{signature}</p>
                </div>

                {(active.highlighted_projects.length > 0 ||
                  active.highlighted_experience.length > 0) ? (
                  <>
                    <Separator />
                    <div className="flex flex-wrap gap-1.5 text-xs">
                      {active.highlighted_experience.map((item) => (
                        <Badge key={item} variant="outline">
                          Exp: {item}
                        </Badge>
                      ))}
                      {active.highlighted_projects.map((item) => (
                        <Badge key={item} variant="secondary">
                          Project: {item}
                        </Badge>
                      ))}
                    </div>
                  </>
                ) : null}
              </div>
            ) : null}

            {activeTab === "edit" ? (
              <form onSubmit={handleSaveEdits} className="space-y-3">
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-1">
                    <Label htmlFor={`subject-${jobId}`}>Subject Line</Label>
                    <Input
                      id={`subject-${jobId}`}
                      value={subjectLine}
                      onChange={(e) => setSubjectLine(e.target.value)}
                      required
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor={`salutation-${jobId}`}>Salutation</Label>
                    <Input
                      id={`salutation-${jobId}`}
                      value={salutation}
                      onChange={(e) => setSalutation(e.target.value)}
                      required
                    />
                  </div>
                </div>

                <div className="space-y-1">
                  <Label htmlFor={`body-${jobId}`}>
                    Body Paragraphs (separate paragraphs with a blank line)
                  </Label>
                  <Textarea
                    id={`body-${jobId}`}
                    value={bodyText}
                    onChange={(e) => setBodyText(e.target.value)}
                    rows={10}
                    required
                  />
                </div>

                <div className="grid gap-3 sm:grid-cols-3">
                  <div className="space-y-1">
                    <Label htmlFor={`closing-${jobId}`}>Closing</Label>
                    <Input
                      id={`closing-${jobId}`}
                      value={closing}
                      onChange={(e) => setClosing(e.target.value)}
                      required
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor={`signature-${jobId}`}>Signature</Label>
                    <Input
                      id={`signature-${jobId}`}
                      value={signature}
                      onChange={(e) => setSignature(e.target.value)}
                      required
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor={`note-${jobId}`}>Change Note</Label>
                    <Input
                      id={`note-${jobId}`}
                      value={changeNote}
                      onChange={(e) => setChangeNote(e.target.value)}
                      placeholder="Optional revision note"
                    />
                  </div>
                </div>

                <Button type="submit" size="sm" disabled={saving}>
                  <Save className="h-3.5 w-3.5" />
                  <span>{saving ? "Saving..." : "Save Cover Letter Changes"}</span>
                </Button>
              </form>
            ) : null}

            {activeTab === "history" ? (
              <div className="space-y-2">
                {detail?.versions.map((ver) => (
                  <div
                    key={ver.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border p-3 text-xs"
                  >
                    <div className="space-y-0.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-semibold">v{ver.version_number}</span>
                        {ver.is_active ? <Badge variant="success">Active</Badge> : null}
                        <Badge variant="outline">{ver.tone}</Badge>
                        <Badge variant="secondary">{ver.source_type}</Badge>
                      </div>
                      <p className="text-muted-foreground">
                        {ver.change_note || "Cover letter snapshot"} · {ver.generation_provider}
                      </p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <Button asChild variant="outline" size="sm">
                        <a href={getCoverLetterDownloadUrl(ver.id, "pdf")}>PDF</a>
                      </Button>
                      <Button asChild variant="outline" size="sm">
                        <a href={getCoverLetterDownloadUrl(ver.id, "docx")}>DOCX</a>
                      </Button>
                      {!ver.is_active ? (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={restoringId === ver.id}
                          onClick={() => handleRestore(ver.id)}
                        >
                          <RotateCcw className="h-3 w-3" />
                          <span>Restore</span>
                        </Button>
                      ) : null}
                    </div>
                  </div>
                ))}
              </div>
            ) : null}
          </>
        ) : (
          <p className="text-xs text-muted-foreground">
            Choose a tone above and click <strong>Generate Letter</strong> to draft a personalized cover letter for {detail?.job.title} at {detail?.job.company_name}.
          </p>
        )}
      </CardContent>
    </Card>
  );
}
