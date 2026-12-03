import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

type StatusKind = "up" | "ok" | "down" | "degraded" | "configured" | "loading";

interface StatusBadgeProps {
  status: StatusKind;
  label?: string;
}

const STATUS_CONFIG: Record<
  StatusKind,
  { variant: "success" | "destructive" | "warning" | "secondary"; dotClass: string; text: string }
> = {
  up: { variant: "success", dotClass: "bg-emerald-500", text: "Connected" },
  ok: { variant: "success", dotClass: "bg-emerald-500", text: "Healthy" },
  down: { variant: "destructive", dotClass: "bg-red-500", text: "Unavailable" },
  degraded: { variant: "warning", dotClass: "bg-amber-500", text: "Degraded" },
  configured: { variant: "secondary", dotClass: "bg-indigo-500", text: "Configured" },
  loading: { variant: "secondary", dotClass: "bg-slate-400 animate-pulse", text: "Checking" },
};

export function StatusBadge({ status, label }: StatusBadgeProps) {
  const config = STATUS_CONFIG[status];
  return (
    <Badge variant={config.variant}>
      <span className={cn("h-1.5 w-1.5 rounded-full", config.dotClass)} aria-hidden="true" />
      <span>{label ?? config.text}</span>
    </Badge>
  );
}
