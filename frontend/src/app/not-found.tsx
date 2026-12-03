import Link from "next/link";
import { ArrowLeft, FileQuestion } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";

export default function NotFound() {
  return (
    <Card className="mx-auto mt-10 max-w-lg">
      <CardContent className="flex flex-col items-center p-8 text-center">
        <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-muted text-muted-foreground">
          <FileQuestion className="h-6 w-6" />
        </div>
        <h2 className="text-lg font-semibold text-foreground">Page not found</h2>
        <p className="mt-1.5 text-sm text-muted-foreground">
          The workspace section you requested does not exist or has been moved.
        </p>
        <Button asChild className="mt-5">
          <Link href="/">
            <ArrowLeft className="h-4 w-4" />
            <span>Back to Dashboard</span>
          </Link>
        </Button>
      </CardContent>
    </Card>
  );
}
