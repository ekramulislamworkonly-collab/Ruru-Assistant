"use client";

import Link from "next/link";
import {
  AlertTriangle,
  Briefcase,
  Building2,
  CheckCircle2,
  ExternalLink,
  FolderGit2,
  GraduationCap,
  Mail,
  MapPin,
  RefreshCw,
  Wand2,
  XCircle,
} from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import type { JobMatchAnalysis } from "@/lib/api/matching";

interface MatchDetailCardProps {
  item: JobMatchAnalysis | null;
  reanalyzing: boolean;
  onReanalyze: (jobId: string) => void;
}

function scoreBadgeVariant(score: number): "success" | "warning" | "destructive" {
  if (score >= 75) return "success";
  if (score >= 50) return "warning";
  return "destructive";
}

function statusBadgeVariant(
  status: string
): "success" | "warning" | "destructive" | "secondary" {
  if (status === "matched" || status === "not_required" || status === "not_specified") {
    return "success";
  }
  if (status === "partial") return "warning";
  if (status === "insufficient" || status === "mismatch" || status === "missing_or_unverified") {
    return "destructive";
  }
  return "secondary";
}

export function MatchDetailCard({ item, reanalyzing, onReanalyze }: MatchDetailCardProps) {
  if (!item) {
    return (
      <Card className="border-dashed">
        <CardContent className="py-16 text-center text-sm text-muted-foreground">
          Select a matched job to inspect its compatibility score, matching skills, missing skills,
          relevant projects, and eligibility concerns.
        </CardContent>
      </Card>
    );
  }

  const { analysis, job, preference_fit } = item;

  return (
    <Card className="sticky top-20">
      <CardHeader className="space-y-3">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={scoreBadgeVariant(item.overall_score)} className="text-sm px-3 py-1">
                {item.overall_score}% Match
              </Badge>
              {!preference_fit.matches_preferences ? (
                <Badge variant="warning">Filtered by Preferences</Badge>
              ) : null}
            </div>
            <CardTitle className="pt-1 text-lg">{job.title}</CardTitle>
            <CardDescription className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
              <span className="inline-flex items-center gap-1 font-medium text-foreground">
                <Building2 className="h-3.5 w-3.5 text-primary" />
                {job.company_name}
              </span>
              {job.location ? (
                <span className="inline-flex items-center gap-1">
                  <MapPin className="h-3.5 w-3.5" />
                  {job.location}
                </span>
              ) : null}
              <Badge variant="outline">{job.primary_source_name}</Badge>
            </CardDescription>
          </div>

          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <Button asChild variant="outline" size="sm">
              <Link href={`/applications?jobId=${job.id}`}>
                <Briefcase className="h-3.5 w-3.5" />
                <span>Prepare Application</span>
              </Link>
            </Button>
            <Button asChild variant="outline" size="sm">
              <Link href={`/customized-resumes?jobId=${job.id}`}>
                <Wand2 className="h-3.5 w-3.5" />
                <span>Customize Resume</span>
              </Link>
            </Button>
            <Button asChild variant="outline" size="sm">
              <Link href={`/cover-letters?jobId=${job.id}`}>
                <Mail className="h-3.5 w-3.5" />
                <span>Cover Letter</span>
              </Link>
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={reanalyzing}
              onClick={() => onReanalyze(job.id)}
            >
              <RefreshCw className={`h-3.5 w-3.5 ${reanalyzing ? "animate-spin" : ""}`} />
              <span>{reanalyzing ? "Analyzing..." : "Re-analyze"}</span>
            </Button>
            <Button asChild size="sm">
              <a href={job.application_url} target="_blank" rel="noreferrer">
                <span>Apply</span>
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </Button>
          </div>
        </div>

        {/* Score bar */}
        <div className="space-y-1">
          <div className="h-2 w-full overflow-hidden rounded-full bg-muted">
            <div
              className="h-full rounded-full bg-primary transition-all"
              style={{ width: `${item.overall_score}%` }}
            />
          </div>
          <p className="text-[11px] text-muted-foreground">
            Provider: <span className="font-mono">{item.analysis_provider}</span> (
            <span className="font-mono">{item.model_name}</span>)
            {item.retry_count > 0 ? ` · Retries: ${item.retry_count}` : ""}
          </p>
        </div>
      </CardHeader>

      <Separator />

      <CardContent className="space-y-5 pt-5">
        {/* Preference Filter Reasons */}
        {!preference_fit.matches_preferences ? (
          <Alert>
            <AlertTriangle className="h-4 w-4 text-amber-500" />
            <AlertTitle>Does not match active preferences</AlertTitle>
            <AlertDescription>
              <ul className="list-disc pl-4">
                {preference_fit.filter_reasons.map((reason, idx) => (
                  <li key={idx}>{reason}</li>
                ))}
              </ul>
            </AlertDescription>
          </Alert>
        ) : null}

        {/* Score Explanation */}
        <div className="rounded-lg border border-border bg-muted/20 p-3.5">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            Score Explanation
          </h4>
          <p className="mt-1.5 text-sm leading-relaxed text-foreground/90">
            {analysis.score_explanation}
          </p>
        </div>

        {/* Skills Breakdown */}
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2 rounded-lg border border-border p-3.5">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-emerald-600 dark:text-emerald-400">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Matching Technical Skills ({analysis.technical_skills_match.score}%)
              </span>
            </div>
            {analysis.technical_skills_match.matched_skills.length > 0 ? (
              <div className="flex flex-wrap gap-1.5">
                {analysis.technical_skills_match.matched_skills.map((skill) => (
                  <Badge key={skill} variant="success">
                    {skill}
                  </Badge>
                ))}
              </div>
            ) : (
              <p className="text-xs text-muted-foreground">No required skills matched.</p>
            )}
            <p className="text-xs text-muted-foreground">
              {analysis.technical_skills_match.summary}
            </p>
          </div>

          <div className="space-y-2 rounded-lg border border-border p-3.5">
            <span className="flex items-center gap-1.5 text-xs font-semibold text-red-600 dark:text-red-400">
              <XCircle className="h-3.5 w-3.5" />
              Missing Required Skills ({analysis.missing_required_skills.length})
            </span>
            {analysis.missing_required_skills.length > 0 ? (
              <div className="flex flex-wrap gap-1.5">
                {analysis.missing_required_skills.map((skill) => (
                  <Badge key={skill} variant="destructive">
                    {skill}
                  </Badge>
                ))}
              </div>
            ) : (
              <p className="text-xs text-muted-foreground">No missing required skills detected.</p>
            )}
          </div>
        </div>

        {/* Preferred Skills Possessed */}
        {analysis.preferred_skills_possessed.length > 0 ? (
          <div className="space-y-2">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Preferred / Relevant Skills You Possess
            </h4>
            <div className="flex flex-wrap gap-1.5">
              {analysis.preferred_skills_possessed.map((skill) => (
                <Badge key={skill} variant="secondary">
                  {skill}
                </Badge>
              ))}
            </div>
          </div>
        ) : null}

        {/* Experience & Education */}
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-1.5 rounded-lg border border-border p-3.5">
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-foreground">
                <Briefcase className="h-3.5 w-3.5 text-primary" />
                Experience Match
              </span>
              <Badge variant={statusBadgeVariant(analysis.experience_match.status)}>
                {analysis.experience_match.status.replaceAll("_", " ")}
              </Badge>
            </div>
            <p className="text-xs text-muted-foreground">
              {analysis.experience_match.candidate_experience_summary}
            </p>
            <p className="text-xs text-foreground/90">{analysis.experience_match.summary}</p>
          </div>

          <div className="space-y-1.5 rounded-lg border border-border p-3.5">
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-foreground">
                <GraduationCap className="h-3.5 w-3.5 text-primary" />
                Education Match
              </span>
              <Badge variant={statusBadgeVariant(analysis.educational_qualification_match.status)}>
                {analysis.educational_qualification_match.status.replaceAll("_", " ")}
              </Badge>
            </div>
            <p className="text-xs text-foreground/90">
              {analysis.educational_qualification_match.summary}
            </p>
          </div>
        </div>

        {/* Relevant Projects */}
        <div className="space-y-2">
          <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            <FolderGit2 className="h-3.5 w-3.5 text-primary" />
            Relevant Projects ({analysis.relevant_projects.length})
          </h4>
          {analysis.relevant_projects.length > 0 ? (
            <div className="space-y-2">
              {analysis.relevant_projects.map((proj) => (
                <div key={proj.project_name} className="rounded-lg border border-border p-3 text-xs">
                  <p className="font-semibold text-foreground">{proj.project_name}</p>
                  <p className="mt-0.5 text-muted-foreground">{proj.relevance_reason}</p>
                  {proj.matched_technologies.length > 0 ? (
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {proj.matched_technologies.map((tech) => (
                        <Badge key={tech} variant="outline" className="text-[11px]">
                          {tech}
                        </Badge>
                      ))}
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">
              No direct project technology overlap detected on your master resume.
            </p>
          )}
        </div>

        {/* Eligibility Concerns */}
        {analysis.eligibility_concerns.length > 0 ? (
          <Alert variant="destructive">
            <AlertTriangle className="h-4 w-4" />
            <AlertTitle>Eligibility &amp; Verification Concerns</AlertTitle>
            <AlertDescription>
              <ul className="list-disc space-y-0.5 pl-4">
                {analysis.eligibility_concerns.map((concern, idx) => (
                  <li key={idx}>{concern}</li>
                ))}
              </ul>
            </AlertDescription>
          </Alert>
        ) : null}
      </CardContent>
    </Card>
  );
}
