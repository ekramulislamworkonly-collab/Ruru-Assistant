import * as React from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";

import { LiveDashboardMetrics } from "@/components/dashboard/live-dashboard-metrics";
import { SystemHealthCard } from "@/components/dashboard/system-health-card";
import { PageHeader } from "@/components/shared/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

export default function DashboardPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="Dashboard"
        description="Live overview of discovered jobs, verified resumes, AI job matches, and tracked applications."
        badge={<Badge variant="secondary">Live Workspace</Badge>}
        actions={
          <div className="flex items-center gap-2">
            <Button asChild size="sm">
              <Link href="/applications">
                <span>Application Tracker</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </Button>
            <Button asChild variant="outline" size="sm">
              <Link href="/settings">
                <span>Settings</span>
              </Link>
            </Button>
          </div>
        }
      />

      <React.Suspense fallback={<Skeleton className="h-32 w-full rounded-xl" />}>
        <LiveDashboardMetrics />
      </React.Suspense>

      <React.Suspense fallback={<Skeleton className="h-44 w-full rounded-xl" />}>
        <SystemHealthCard />
      </React.Suspense>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Architecture Stack</CardTitle>
            <CardDescription>End-to-end open-source job search automation platform</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="flex items-center justify-between rounded-lg border border-border px-3.5 py-2.5">
              <span className="text-muted-foreground">Frontend Stack</span>
              <span className="font-medium">Next.js, React, TypeScript, Tailwind, shadcn/ui</span>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-border px-3.5 py-2.5">
              <span className="text-muted-foreground">Backend Stack</span>
              <span className="font-medium">Python, FastAPI, Pydantic, SQLAlchemy, Playwright</span>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-border px-3.5 py-2.5">
              <span className="text-muted-foreground">Data &amp; Queue</span>
              <span className="font-medium">PostgreSQL 16 + Redis 7 + Celery</span>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-border px-3.5 py-2.5">
              <span className="text-muted-foreground">AI &amp; Privacy</span>
              <span className="font-medium">OpenAI SDK / Local Ollama + Strict Fact Checks</span>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Active Capabilities</CardTitle>
            <CardDescription>Verified modules ready across the workspace</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm text-muted-foreground">
            <div className="rounded-lg border border-border px-3.5 py-2.5">
              <span className="font-medium text-foreground">Job Sources &amp; Discovery:</span>{" "}
              Multi-adapter ingestion (`rss_feed`, `telegram`, `job_website`, `company_career`), deduplication, and scan logs.
            </div>
            <div className="rounded-lg border border-border px-3.5 py-2.5">
              <span className="font-medium text-foreground">Matching, Resumes &amp; Letters:</span>{" "}
              9-part AI scoring, factual ATS PDF/DOCX resume tailoring, and personalized cover letters.
            </div>
            <div className="rounded-lg border border-border px-3.5 py-2.5">
              <span className="font-medium text-foreground">Application Assistance &amp; Tracking:</span>{" "}
              Approval-gated Playwright submission, Searchable Table, Kanban Tracker, Notes, and Activity Logs.
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
