import type { LucideIcon } from "lucide-react";
import {
  Bell,
  BriefcaseBusiness,
  Compass,
  FileText,
  Globe,
  LayoutDashboard,
  Mail,
  Settings,
  Sparkles,
  User,
  Wand2,
} from "lucide-react";

export interface NavItem {
  title: string;
  href: string;
  icon: LucideIcon;
  description: string;
  badge?: string;
}

export interface NavGroup {
  label: string;
  items: NavItem[];
}

export const NAV_GROUPS: NavGroup[] = [
  {
    label: "Workspace",
    items: [
      {
        title: "Dashboard",
        href: "/",
        icon: LayoutDashboard,
        description: "Platform overview, system health, and readiness metrics.",
      },
      {
        title: "Job Discovery",
        href: "/jobs",
        icon: Compass,
        description: "Browse and filter discovered opportunities (Phase 2+).",
      },
      {
        title: "Job Matches",
        href: "/matches",
        icon: Sparkles,
        description: "AI compatibility scores, skill gaps, and preference filters.",
      },
      {
        title: "Master Resume",
        href: "/resumes",
        icon: FileText,
        description: "Upload, parse, edit, and version your master resume.",
      },
      {
        title: "Tailored Resumes",
        href: "/customized-resumes",
        icon: Wand2,
        description: "Generate ATS-friendly job-specific PDF & DOCX resumes.",
      },
      {
        title: "Cover Letters",
        href: "/cover-letters",
        icon: Mail,
        description: "Draft, tone-tune, edit, and export personalized cover letters.",
      },
      {
        title: "Job Sources",
        href: "/sources",
        icon: Globe,
        description: "Configure boards, career portals, and feed integrations.",
      },
      {
        title: "Application Tracker",
        href: "/applications",
        icon: BriefcaseBusiness,
        description: "Track submitted applications, stages, and follow-ups.",
      },
    ],
  },
  {
    label: "System",
    items: [
      {
        title: "Notifications",
        href: "/notifications",
        icon: Bell,
        description: "System alerts, job matches, and pipeline updates.",
      },
      {
        title: "Profile",
        href: "/profile",
        icon: User,
        description: "Manage personal details, career links, and password.",
      },
      {
        title: "Settings",
        href: "/settings",
        icon: Settings,
        description: "Appearance, API configuration, and workspace preferences.",
      },
    ],
  },
];
