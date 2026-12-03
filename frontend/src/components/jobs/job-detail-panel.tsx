"use client";

import Link from "next/link";
import {
  Briefcase,
  Building2,
  Calendar,
  Clock,
  DollarSign,
  ExternalLink,
  GraduationCap,
  Layers,
  Mail,
  MapPin,
  Wand2,
} from "lucide-react";

import { CoverLetterWorkspace } from "@/components/cover-letter/cover-letter-workspace";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import type { DiscoveredJob } from "@/lib/api/jobs";

interface JobDetailPanelProps {
  job: DiscoveredJob | null;
}

export function JobDetailPanel({ job }: JobDetailPanelProps) {
  if (!job) {
    return (
      <Card className="border-dashed">
        <CardContent className="py-16 text-center text-sm text-muted-foreground">
          Select a discovered job listing to inspect its full description, extracted requirements,
          and source references.
        </CardContent>
      </Card>
    );
  }

  return (
    <Card className="sticky top-20">
      <CardHeader className="space-y-3">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="space-y-1">
            <CardTitle className="text-lg leading-snug">{job.title}</CardTitle>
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
              <span className="inline-flex items-center gap-1">
                <Calendar className="h-3.5 w-3.5" />
                Discovered {new Date(job.discovered_at).toLocaleDateString()}
              </span>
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
              <a href="#job-cover-letter">
                <Mail className="h-3.5 w-3.5" />
                <span>Cover Letter</span>
              </a>
            </Button>
            <Button asChild variant="outline" size="sm">
              <Link href={`/customized-resumes?jobId=${job.id}`}>
                <Wand2 className="h-3.5 w-3.5" />
                <span>Customize Resume</span>
              </Link>
            </Button>
            <Button asChild size="sm">
              <a href={job.application_url} target="_blank" rel="noreferrer">
                <span>Apply Now</span>
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </Button>
          </div>
        </div>

        <div className="flex flex-wrap gap-1.5">
          <Badge variant="secondary">{job.primary_source_name}</Badge>
          {job.employment_type ? <Badge variant="outline">{job.employment_type}</Badge> : null}
          {job.salary ? (
            <Badge variant="success">
              <DollarSign className="h-3 w-3" />
              {job.salary}
            </Badge>
          ) : null}
          {job.source_references.length > 1 ? (
            <Badge variant="outline">
              <Layers className="h-3 w-3" />
              {job.source_references.length} consolidated sources
            </Badge>
          ) : null}
        </div>
      </CardHeader>

      <Separator />

      <CardContent className="space-y-5 pt-5">
        {/* Extracted Requirements Grid */}
        <div className="grid gap-3 text-xs sm:grid-cols-2">
          <div className="rounded-lg border border-border bg-muted/20 p-3">
            <p className="flex items-center gap-1.5 font-medium text-muted-foreground">
              <Briefcase className="h-3.5 w-3.5 text-primary" />
              Experience Requirements
            </p>
            <p className="mt-1 text-sm text-foreground">
              {job.experience_requirements || "Not specified in posting"}
            </p>
          </div>

          <div className="rounded-lg border border-border bg-muted/20 p-3">
            <p className="flex items-center gap-1.5 font-medium text-muted-foreground">
              <GraduationCap className="h-3.5 w-3.5 text-primary" />
              Educational Qualifications
            </p>
            <p className="mt-1 text-sm text-foreground">
              {job.educational_qualifications || "Not specified in posting"}
            </p>
          </div>

          <div className="rounded-lg border border-border bg-muted/20 p-3">
            <p className="flex items-center gap-1.5 font-medium text-muted-foreground">
              <Clock className="h-3.5 w-3.5 text-primary" />
              Application Deadline
            </p>
            <p className="mt-1 text-sm text-foreground">
              {job.application_deadline || "Not specified"}
            </p>
          </div>

          <div className="rounded-lg border border-border bg-muted/20 p-3">
            <p className="font-medium text-muted-foreground">Application Link</p>
            <a
              href={job.application_url}
              target="_blank"
              rel="noreferrer"
              className="mt-1 block truncate font-mono text-xs text-primary hover:underline"
            >
              {job.application_url}
            </a>
          </div>
        </div>

        {/* Required Skills */}
        <div className="space-y-2">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            Required Skills
          </h4>
          {job.required_skills.length > 0 ? (
            <div className="flex flex-wrap gap-1.5">
              {job.required_skills.map((skill) => (
                <Badge key={skill} variant="secondary">
                  {skill}
                </Badge>
              ))}
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">No explicit skill tags extracted.</p>
          )}
        </div>

        {/* Description */}
        <div className="space-y-2">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            Job Description
          </h4>
          <div className="max-h-72 overflow-y-auto whitespace-pre-line rounded-lg border border-border bg-muted/10 p-3.5 text-sm leading-relaxed text-foreground/90">
            {job.description}
          </div>
        </div>

        {/* Original Source References */}
        <div className="space-y-2">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            Preserved Original Source References ({job.source_references.length})
          </h4>
          <div className="space-y-1.5">
            {job.source_references.map((ref) => (
              <div
                key={ref.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border px-3 py-2 text-xs"
              >
                <div className="flex items-center gap-2">
                  <Badge variant="outline">{ref.source_name}</Badge>
                  <span className="text-muted-foreground">
                    Seen {new Date(ref.last_seen_at).toLocaleString()}
                  </span>
                </div>
                <a
                  href={ref.original_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-primary hover:underline"
                >
                  <span>Original Link</span>
                  <ExternalLink className="h-3 w-3" />
                </a>
              </div>
            ))}
          </div>
        </div>
        {/* Cover Letter Generation (directly on Job Details) */}
        <div id="job-cover-letter" className="pt-2">
          <CoverLetterWorkspace key={job.id} jobId={job.id} compact />
        </div>
      </CardContent>
    </Card>
  );
}
