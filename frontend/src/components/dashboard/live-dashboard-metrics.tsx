"use client";

import * as React from "react";
import Link from "next/link";
import {
  BriefcaseBusiness,
  CheckCircle2,
  Compass,
  FileText,
  Globe,
  Mail,
  Sparkles,
  Wand2,
} from "lucide-react";

import { Card, CardContent, CardDescription, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchDashboardStats, type DashboardStats } from "@/lib/api/applications";

export function LiveDashboardMetrics() {
  const [stats, setStats] = React.useState<DashboardStats | null>(null);
  const [loading, setLoading] = React.useState(true);

  React.useEffect(() => {
    let cancelled = false;
    fetchDashboardStats()
      .then((res) => {
        if (!cancelled) setStats(res);
      })
      .catch(() => {
        /* unauthenticated or backend unavailable — leave null rather than hardcoded fake counts */
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (loading) {
    return (
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[1, 2, 3, 4].map((idx) => (
          <Skeleton key={idx} className="h-28 w-full rounded-xl" />
        ))}
      </div>
    );
  }

  const cards = [
    {
      label: "Discovered Jobs",
      value: stats ? String(stats.discovered_jobs_count) : "—",
      hint: stats
        ? `${stats.match_analyses_count} matched with AI`
        : "Sign in to load live DB counts",
      icon: Compass,
      href: "/jobs",
    },
    {
      label: "Master Resume Versions",
      value: stats ? String(stats.master_resume_versions_count) : "—",
      hint: stats
        ? `${stats.customized_resumes_count} tailored resumes · ${stats.cover_letters_count} cover letters`
        : "Sign in to view resume records",
      icon: FileText,
      href: "/resumes",
    },
    {
      label: "Connected Sources",
      value: stats ? String(stats.connected_sources_count) : "—",
      hint: stats
        ? `${stats.enabled_sources_count} enabled sources active`
        : "Sign in to view configured feeds",
      icon: Globe,
      href: "/sources",
    },
    {
      label: "Tracked Applications",
      value: stats ? String(stats.total_applications_count) : "—",
      hint: stats
        ? `${stats.submitted_applications_count} submitted · ${stats.interview_scheduled_count} interviews`
        : "Sign in to view pipeline status",
      icon: BriefcaseBusiness,
      href: "/applications",
    },
  ];

  const secondaryCards = stats
    ? [
        {
          label: "AI Match Analyses",
          value: String(stats.match_analyses_count),
          icon: Sparkles,
          href: "/matches",
        },
        {
          label: "Tailored Resumes",
          value: String(stats.customized_resumes_count),
          icon: Wand2,
          href: "/customized-resumes",
        },
        {
          label: "Cover Letters",
          value: String(stats.cover_letters_count),
          icon: Mail,
          href: "/cover-letters",
        },
        {
          label: "Submitted + Interviews",
          value: String(stats.submitted_applications_count + stats.interview_scheduled_count),
          icon: CheckCircle2,
          href: "/applications",
        },
      ]
    : [];

  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map((metric) => {
          const Icon = metric.icon;
          return (
            <Link key={metric.label} href={metric.href} className="group block">
              <Card className="h-full transition-colors group-hover:border-primary/40">
                <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                  <CardDescription className="font-medium">{metric.label}</CardDescription>
                  <Icon className="h-4 w-4 text-muted-foreground transition-colors group-hover:text-primary" />
                </CardHeader>
                <CardContent>
                  <div className="text-2xl font-bold tracking-tight">{metric.value}</div>
                  <p className="mt-1 text-xs text-muted-foreground">{metric.hint}</p>
                </CardContent>
              </Card>
            </Link>
          );
        })}
      </div>

      {secondaryCards.length > 0 ? (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {secondaryCards.map((item) => {
            const Icon = item.icon;
            return (
              <Link key={item.label} href={item.href} className="group block">
                <Card className="transition-colors group-hover:border-primary/40">
                  <CardContent className="flex items-center justify-between p-4">
                    <div>
                      <p className="text-xs text-muted-foreground">{item.label}</p>
                      <p className="mt-0.5 text-lg font-semibold text-foreground">{item.value}</p>
                    </div>
                    <Icon className="h-4 w-4 text-muted-foreground group-hover:text-primary" />
                  </CardContent>
                </Card>
              </Link>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
