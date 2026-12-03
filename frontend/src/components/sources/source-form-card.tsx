"use client";

import * as React from "react";
import { AlertCircle, Info, Plus, Save, X } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type {
  AdapterMetadata,
  JobSource,
  JobSourceCreatePayload,
  JobSourceUpdatePayload,
  SourceType,
} from "@/lib/api/job-sources";

interface SourceFormCardProps {
  adapters: AdapterMetadata[];
  editingSource: JobSource | null;
  submitting: boolean;
  serverError: string | null;
  onCancel: () => void;
  onCreate: (payload: JobSourceCreatePayload) => Promise<void>;
  onUpdate: (sourceId: string, payload: JobSourceUpdatePayload) => Promise<void>;
}

const SOURCE_PLACEHOLDERS: Record<SourceType, string> = {
  job_website: "https://remotive.com/api/remote-jobs",
  company_career_page: "https://boards-api.greenhouse.io/v1/boards/company/jobs",
  telegram: "https://t.me/your_jobs_channel",
  rss_feed: "https://remotive.com/remote-jobs/feed",
  other: "https://example.com/jobs.json",
};

const INTERVAL_PRESETS = [
  { label: "Every 15 minutes", value: 15 },
  { label: "Every 30 minutes", value: 30 },
  { label: "Every 1 hour", value: 60 },
  { label: "Every 3 hours", value: 180 },
  { label: "Every 6 hours", value: 360 },
  { label: "Every 12 hours", value: 720 },
  { label: "Every 24 hours", value: 1440 },
];

export function SourceFormCard({
  adapters,
  editingSource,
  submitting,
  serverError,
  onCancel,
  onCreate,
  onUpdate,
}: SourceFormCardProps) {
  const [name, setName] = React.useState(editingSource?.name ?? "");
  const [url, setUrl] = React.useState(editingSource?.url ?? "");
  const [sourceType, setSourceType] = React.useState<SourceType>(
    editingSource?.source_type ?? "rss_feed"
  );
  const [intervalMinutes, setIntervalMinutes] = React.useState<number>(
    editingSource?.monitoring_interval_minutes ?? 60
  );
  const [isEnabled, setIsEnabled] = React.useState<boolean>(editingSource?.is_enabled ?? true);
  const [telegramChatId, setTelegramChatId] = React.useState<string>(
    typeof editingSource?.config?.chat_id === "string" ? editingSource.config.chat_id : ""
  );
  const [telegramBotToken, setTelegramBotToken] = React.useState<string>("");
  const [clearToken, setClearToken] = React.useState<boolean>(false);
  const [validationError, setValidationError] = React.useState<string | null>(null);

  const activeAdapter = adapters.find((a) => a.source_type === sourceType);

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setValidationError(null);

    if (name.trim().length < 2) {
      setValidationError("Source name must be at least 2 characters.");
      return;
    }
    if (!url.trim()) {
      setValidationError("Source URL is required.");
      return;
    }
    if (!Number.isFinite(intervalMinutes) || intervalMinutes < 5 || intervalMinutes > 10080) {
      setValidationError("Monitoring interval must be between 5 and 10,080 minutes (7 days).");
      return;
    }

    const config: Record<string, unknown> =
      sourceType === "telegram" && telegramChatId.trim()
        ? { chat_id: telegramChatId.trim() }
        : {};

    if (editingSource) {
      await onUpdate(editingSource.id, {
        name: name.trim(),
        url: url.trim(),
        source_type: sourceType,
        monitoring_interval_minutes: intervalMinutes,
        is_enabled: isEnabled,
        config,
        telegram_bot_token: telegramBotToken.trim() || null,
        clear_telegram_bot_token: clearToken,
      });
    } else {
      await onCreate({
        name: name.trim(),
        url: url.trim(),
        source_type: sourceType,
        monitoring_interval_minutes: intervalMinutes,
        is_enabled: isEnabled,
        config,
        telegram_bot_token: telegramBotToken.trim() || null,
      });
    }
  };

  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-4">
        <div>
          <CardTitle>{editingSource ? `Edit "${editingSource.name}"` : "Add Job Source"}</CardTitle>
          <CardDescription>
            Configure a job board, company career portal, Telegram channel, or RSS feed.
          </CardDescription>
        </div>
        <Button type="button" variant="ghost" size="icon" onClick={onCancel} aria-label="Close form">
          <X className="h-4 w-4" />
        </Button>
      </CardHeader>

      <form onSubmit={(e) => void handleSubmit(e)} noValidate>
        <CardContent className="space-y-5">
          {validationError || serverError ? (
            <Alert variant="destructive">
              <AlertCircle className="h-4 w-4" />
              <AlertTitle>Configuration error</AlertTitle>
              <AlertDescription>{validationError ?? serverError}</AlertDescription>
            </Alert>
          ) : null}

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="source-name">Source Name</Label>
              <Input
                id="source-name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Remotive Engineering Feed"
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="source-type">Source Type</Label>
              <select
                id="source-type"
                value={sourceType}
                onChange={(e) => setSourceType(e.target.value as SourceType)}
                className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm shadow-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <option value="job_website">Job Website</option>
                <option value="company_career_page">Company Career Page</option>
                <option value="telegram">Telegram Group / Channel</option>
                <option value="rss_feed">RSS / Atom Feed</option>
                <option value="other">Other Supported Source</option>
              </select>
            </div>

            <div className="space-y-1.5 sm:col-span-2">
              <Label htmlFor="source-url">
                {sourceType === "telegram" ? "Telegram Channel URL or @handle" : "Source URL"}
              </Label>
              <Input
                id="source-url"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder={SOURCE_PLACEHOLDERS[sourceType]}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="source-interval">Monitoring Interval</Label>
              <select
                id="source-interval"
                value={INTERVAL_PRESETS.some((p) => p.value === intervalMinutes) ? intervalMinutes : "custom"}
                onChange={(e) => {
                  if (e.target.value !== "custom") {
                    setIntervalMinutes(Number(e.target.value));
                  }
                }}
                className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm shadow-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                {INTERVAL_PRESETS.map((preset) => (
                  <option key={preset.value} value={preset.value}>
                    {preset.label}
                  </option>
                ))}
                {!INTERVAL_PRESETS.some((p) => p.value === intervalMinutes) ? (
                  <option value="custom">Custom ({intervalMinutes} minutes)</option>
                ) : null}
              </select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="source-interval-custom">Custom Interval (minutes, min 5)</Label>
              <Input
                id="source-interval-custom"
                type="number"
                min={5}
                max={10080}
                value={intervalMinutes}
                onChange={(e) => setIntervalMinutes(Number(e.target.value) || 60)}
              />
            </div>
          </div>

          {sourceType === "telegram" ? (
            <div className="space-y-3 rounded-lg border border-border bg-muted/30 p-4">
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-medium text-foreground">
                  Telegram Configuration
                </span>
                <Badge variant="secondary">Public Channels: No Token Needed</Badge>
              </div>
              <p className="text-xs text-muted-foreground">
                Joined someone else&apos;s <strong>public channel</strong>? Just enter{" "}
                <code className="font-mono">https://t.me/channel_name</code> above and leave Bot
                Token blank. Only enter a Bot Token if connecting your own bot-enabled channel/group.
              </p>
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1">
                  <Label htmlFor="tg-chat-id">Chat ID / @username (optional override)</Label>
                  <Input
                    id="tg-chat-id"
                    value={telegramChatId}
                    onChange={(e) => setTelegramChatId(e.target.value)}
                    placeholder="@channel_name or -1001234567890"
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="tg-bot-token">
                    Bot Token (optional — only for Bot API)
                    {editingSource?.has_telegram_bot_token
                      ? ` · Saved: ${editingSource.telegram_bot_token_masked}`
                      : ""}
                  </Label>
                  <Input
                    id="tg-bot-token"
                    type="password"
                    value={telegramBotToken}
                    onChange={(e) => setTelegramBotToken(e.target.value)}
                    placeholder={
                      editingSource?.has_telegram_bot_token
                        ? "Leave blank to keep existing token"
                        : "Optional for public channels"
                    }
                  />
                </div>
              </div>
              {editingSource?.has_telegram_bot_token ? (
                <label className="inline-flex items-center gap-2 text-xs text-muted-foreground cursor-pointer">
                  <input
                    type="checkbox"
                    checked={clearToken}
                    onChange={(e) => setClearToken(e.target.checked)}
                    className="rounded border-border"
                  />
                  <span>Clear stored Bot Token</span>
                </label>
              ) : null}
            </div>
          ) : null}

          {activeAdapter ? (
            <Alert>
              <Info className="h-4 w-4 text-primary" />
              <AlertTitle>{activeAdapter.display_name} Integration Notes</AlertTitle>
              <AlertDescription className="space-y-1 pt-1">
                <p>{activeAdapter.description}</p>
                <ul className="list-disc space-y-0.5 pl-4">
                  {activeAdapter.setup_instructions.map((step, i) => (
                    <li key={i}>{step}</li>
                  ))}
                </ul>
              </AlertDescription>
            </Alert>
          ) : null}

          <label className="inline-flex items-center gap-2 text-sm text-foreground cursor-pointer">
            <input
              type="checkbox"
              checked={isEnabled}
              onChange={(e) => setIsEnabled(e.target.checked)}
              className="rounded border-border"
            />
            <span>Enable this job source</span>
          </label>
        </CardContent>

        <CardFooter className="flex justify-end gap-2">
          <Button type="button" variant="outline" onClick={onCancel} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" disabled={submitting}>
            {editingSource ? <Save className="h-4 w-4" /> : <Plus className="h-4 w-4" />}
            <span>
              {submitting
                ? "Saving..."
                : editingSource
                  ? "Save Changes"
                  : "Add Job Source"}
            </span>
          </Button>
        </CardFooter>
      </form>
    </Card>
  );
}
