"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { LogOut, Menu, User } from "lucide-react";

import { ThemeToggle } from "@/components/layout/theme-toggle";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { NAV_GROUPS } from "@/config/navigation";

interface TopbarProps {
  onMenuClick: () => void;
}

export function Topbar({ onMenuClick }: TopbarProps) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuth();
  const [loggingOut, setLoggingOut] = React.useState(false);

  const allItems = NAV_GROUPS.flatMap((group) => group.items);
  const currentItem =
    allItems.find((item) =>
      item.href === "/" ? pathname === "/" : pathname === item.href || pathname.startsWith(`${item.href}/`)
    ) ?? allItems[0];

  const handleLogout = async () => {
    setLoggingOut(true);
    try {
      await logout();
      router.replace("/login");
    } finally {
      setLoggingOut(false);
    }
  };

  return (
    <header className="sticky top-0 z-30 flex h-16 shrink-0 items-center justify-between border-b border-border bg-card/80 px-4 backdrop-blur-md sm:px-6">
      <div className="flex items-center gap-3">
        <Button
          type="button"
          variant="outline"
          size="icon"
          onClick={onMenuClick}
          className="lg:hidden"
          aria-label="Open navigation menu"
        >
          <Menu className="h-4 w-4" />
        </Button>

        <div className="flex items-center gap-2.5">
          <span className="text-sm font-medium text-foreground">{currentItem.title}</span>
          <Badge variant="secondary" className="hidden sm:inline-flex">
            Phase 2
          </Badge>
        </div>
      </div>

      <div className="flex items-center gap-2.5">
        {user ? (
          <>
            <Button asChild variant="ghost" size="sm" className="gap-2">
              <Link href="/profile">
                <User className="h-4 w-4 text-primary" />
                <span className="hidden max-w-[160px] truncate sm:inline">{user.full_name}</span>
              </Link>
            </Button>

            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void handleLogout()}
              disabled={loggingOut}
              aria-label="Log out"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">{loggingOut ? "Signing out..." : "Log out"}</span>
            </Button>
          </>
        ) : null}

        <ThemeToggle variant="icon" />
      </div>
    </header>
  );
}
