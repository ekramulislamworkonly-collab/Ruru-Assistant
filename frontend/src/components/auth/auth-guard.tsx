"use client";

import * as React from "react";
import { usePathname, useRouter } from "next/navigation";

import { useAuth } from "@/components/providers/auth-provider";
import { Skeleton } from "@/components/ui/skeleton";

const PUBLIC_AUTH_ROUTES = new Set(["/login", "/register"]);

export function isPublicAuthRoute(pathname: string): boolean {
  return PUBLIC_AUTH_ROUTES.has(pathname);
}

export function AuthGuard({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { isAuthenticated, isLoading } = useAuth();

  const isPublic = isPublicAuthRoute(pathname);

  React.useEffect(() => {
    if (isLoading) return;

    if (!isPublic && !isAuthenticated) {
      const nextParam = pathname && pathname !== "/" ? `?next=${encodeURIComponent(pathname)}` : "";
      router.replace(`/login${nextParam}`);
    } else if (isPublic && isAuthenticated) {
      router.replace("/");
    }
  }, [isLoading, isPublic, isAuthenticated, pathname, router]);

  if (isLoading) {
    return (
      <div className="flex min-h-[60vh] flex-col justify-center space-y-4 p-6">
        <Skeleton className="h-8 w-56" />
        <Skeleton className="h-28 w-full rounded-xl" />
        <div className="grid gap-4 sm:grid-cols-2">
          <Skeleton className="h-32 rounded-xl" />
          <Skeleton className="h-32 rounded-xl" />
        </div>
      </div>
    );
  }

  if (!isPublic && !isAuthenticated) {
    return null;
  }

  if (isPublic && isAuthenticated) {
    return null;
  }

  return <>{children}</>;
}
