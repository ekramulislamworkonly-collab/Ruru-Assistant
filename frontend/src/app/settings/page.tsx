import Link from "next/link";
import type { Metadata } from "next";

import { ThemeToggle } from "@/components/layout/theme-toggle";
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
import { getApiBaseUrl } from "@/lib/api/client";

export const metadata: Metadata = {
  title: "Settings",
};

export default function SettingsPage() {
  const apiUrl = getApiBaseUrl();

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings"
        description="Configure interface theme preferences, security links, and environment connectivity."
        badge={<Badge variant="secondary">Workspace Ready</Badge>}
      />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Appearance</CardTitle>
            <CardDescription>
              Switch between light, dark, or system-synchronized themes.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className="text-sm font-medium text-foreground">Color Theme</p>
              <p className="text-xs text-muted-foreground">
                Applied instantaneously across all dashboard routes.
              </p>
            </div>
            <ThemeToggle variant="segmented" />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>API &amp; Quick Navigation</CardTitle>
            <CardDescription>
              Runtime connectivity and key configuration modules.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="flex items-center justify-between rounded-lg border border-border px-3.5 py-2.5">
              <span className="text-muted-foreground">Backend Base URL</span>
              <code className="font-mono text-xs text-foreground">{apiUrl}</code>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-border px-3.5 py-2.5">
              <span className="text-muted-foreground">Health Endpoint</span>
              <code className="font-mono text-xs text-foreground">/api/v1/health</code>
            </div>
            <div className="flex flex-wrap gap-2 pt-1">
              <Button asChild variant="outline" size="sm">
                <Link href="/profile">Account &amp; Password</Link>
              </Button>
              <Button asChild variant="outline" size="sm">
                <Link href="/notifications">Email SMTP Settings</Link>
              </Button>
              <Button asChild variant="outline" size="sm">
                <Link href="/sources">Job Sources</Link>
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
