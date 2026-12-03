"use client";

import * as React from "react";
import {
  AlertCircle,
  CheckCircle2,
  Download,
  Eye,
  FileText,
  History,
  Pencil,
  Upload,
} from "lucide-react";

import { ResumeEditor } from "@/components/resume/resume-editor";
import { ResumePreview } from "@/components/resume/resume-preview";
import { ResumeVersionHistory } from "@/components/resume/resume-version-history";
import { PageHeader } from "@/components/shared/page-header";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/client";
import {
  fetchMasterResumeState,
  getMasterResumeDownloadUrl,
  restoreMasterResumeVersion,
  saveMasterResumeEdits,
  uploadMasterResume,
  type MasterResumeStateResponse,
  type StructuredResumeData,
  type VerificationFlag,
} from "@/lib/api/master-resume";

type ActiveTab = "editor" | "preview" | "history";

const MAX_FILE_BYTES = 10 * 1024 * 1024;
const ALLOWED_EXTENSIONS = [".pdf", ".docx"];

function validateSelectedFile(file: File): string | null {
  const lower = file.name.toLowerCase();
  const hasValidExt = ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext));
  if (!hasValidExt) {
    return "Unsupported file type. Please upload a PDF (.pdf) or Word (.docx) document.";
  }
  if (file.size === 0) {
    return "The selected file is empty.";
  }
  if (file.size > MAX_FILE_BYTES) {
    return "File is larger than the 10 MB limit.";
  }
  return null;
}

export default function MasterResumePage() {
  const fileInputRef = React.useRef<HTMLInputElement | null>(null);

  const [state, setState] = React.useState<MasterResumeStateResponse | null>(null);
  const [draftData, setDraftData] = React.useState<StructuredResumeData | null>(null);
  const [draftFlags, setDraftFlags] = React.useState<VerificationFlag[]>([]);
  const [activeTab, setActiveTab] = React.useState<ActiveTab>("editor");

  const [loading, setLoading] = React.useState(true);
  const [uploading, setUploading] = React.useState(false);
  const [saving, setSaving] = React.useState(false);
  const [restoringId, setRestoringId] = React.useState<string | null>(null);
  const [dragging, setDragging] = React.useState(false);

  const [banner, setBanner] = React.useState<{
    type: "success" | "error";
    title: string;
    message: string;
  } | null>(null);

  const applyLoadedState = (loaded: MasterResumeStateResponse) => {
    setState(loaded);
    if (loaded.active_version) {
      setDraftData(loaded.active_version.structured_data);
      setDraftFlags(loaded.active_version.verification_flags);
    } else {
      setDraftData(null);
      setDraftFlags([]);
    }
  };

  React.useEffect(() => {
    let active = true;

    fetchMasterResumeState()
      .then((loaded) => {
        if (!active) return;
        applyLoadedState(loaded);
      })
      .catch((err) => {
        if (!active) return;
        setBanner({
          type: "error",
          title: "Unable to load master resume",
          message: err instanceof ApiError ? err.message : "Failed to fetch master resume.",
        });
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  const handleFileUpload = async (file: File) => {
    setBanner(null);
    const validationError = validateSelectedFile(file);
    if (validationError) {
      setBanner({
        type: "error",
        title: "Invalid file",
        message: validationError,
      });
      return;
    }

    setUploading(true);
    try {
      const updated = await uploadMasterResume(file);
      applyLoadedState(updated);
      setActiveTab("editor");
      setBanner({
        type: "success",
        title: "Master resume parsed and saved",
        message: `Uploaded "${file.name}" as Version ${updated.active_version?.version_number ?? 1}. Review any flagged items below.`,
      });
    } catch (err) {
      setBanner({
        type: "error",
        title: "Upload failed",
        message: err instanceof ApiError ? err.message : "Failed to upload and parse resume.",
      });
    } finally {
      setUploading(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  };

  const handleSaveEdits = async (changeNote: string) => {
    if (!draftData) return;
    setBanner(null);
    setSaving(true);
    try {
      const updated = await saveMasterResumeEdits({
        structured_data: draftData,
        verification_flags: draftFlags,
        change_note: changeNote,
      });
      applyLoadedState(updated);
      setBanner({
        type: "success",
        title: "Master resume saved",
        message: `Saved edits as Version ${updated.active_version?.version_number ?? ""}.`,
      });
    } catch (err) {
      setBanner({
        type: "error",
        title: "Save failed",
        message: err instanceof ApiError ? err.message : "Failed to save master resume edits.",
      });
    } finally {
      setSaving(false);
    }
  };

  const handleRestoreVersion = async (versionId: string) => {
    setBanner(null);
    setRestoringId(versionId);
    try {
      const updated = await restoreMasterResumeVersion(versionId);
      applyLoadedState(updated);
      setActiveTab("editor");
      setBanner({
        type: "success",
        title: "Version restored",
        message: `Restored into active Version ${updated.active_version?.version_number ?? ""}.`,
      });
    } catch (err) {
      setBanner({
        type: "error",
        title: "Restore failed",
        message: err instanceof ApiError ? err.message : "Failed to restore resume version.",
      });
    } finally {
      setRestoringId(null);
    }
  };

  const activeVersion = state?.active_version ?? null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Master Resume Management"
        description="Upload your master PDF or DOCX resume, verify extracted details, edit sections, and track versions."
        badge={
          activeVersion ? (
            <Badge variant="success">v{activeVersion.version_number} Active</Badge>
          ) : (
            <Badge variant="outline">Phase 3</Badge>
          )
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {activeVersion ? (
              <Button asChild variant="outline" size="sm">
                <a href={getMasterResumeDownloadUrl(activeVersion.id)} download>
                  <Download className="h-3.5 w-3.5" />
                  <span>Download Original</span>
                </a>
              </Button>
            ) : null}

            <Button
              type="button"
              size="sm"
              disabled={uploading}
              onClick={() => fileInputRef.current?.click()}
            >
              <Upload className="h-3.5 w-3.5" />
              <span>
                {uploading
                  ? "Extracting & Parsing..."
                  : activeVersion
                    ? "Replace Master Resume"
                    : "Upload Master Resume"}
              </span>
            </Button>
          </div>
        }
      />

      <input
        ref={fileInputRef}
        type="file"
        accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        className="hidden"
        onChange={(e) => {
          const selected = e.target.files?.[0];
          if (selected) {
            void handleFileUpload(selected);
          }
        }}
      />

      {banner ? (
        <Alert variant={banner.type === "error" ? "destructive" : "success"}>
          {banner.type === "error" ? (
            <AlertCircle className="h-4 w-4" />
          ) : (
            <CheckCircle2 className="h-4 w-4" />
          )}
          <AlertTitle>{banner.title}</AlertTitle>
          <AlertDescription>{banner.message}</AlertDescription>
        </Alert>
      ) : null}

      {/* Drag & Drop Upload Box */}
      <Card
        className={
          dragging
            ? "border-primary bg-accent/40 transition-colors"
            : "border-dashed transition-colors"
        }
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          const dropped = e.dataTransfer.files?.[0];
          if (dropped) {
            void handleFileUpload(dropped);
          }
        }}
      >
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-muted text-primary">
              <FileText className="h-5 w-5" />
            </div>
            <div>
              <CardTitle className="text-sm">
                {activeVersion
                  ? `Active Source Document: ${activeVersion.original_filename}`
                  : "Upload your Master Resume (PDF or DOCX)"}
              </CardTitle>
              <CardDescription>
                Drag and drop a `.pdf` or `.docx` file (up to 10 MB). Your original uploaded file is
                preserved and stored separately from future customized resumes.
              </CardDescription>
            </div>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={uploading}
            onClick={() => fileInputRef.current?.click()}
          >
            <Upload className="h-3.5 w-3.5" />
            <span>{uploading ? "Processing..." : "Browse File"}</span>
          </Button>
        </CardHeader>
      </Card>

      {loading ? (
        <div className="space-y-4">
          <Skeleton className="h-12 w-72" />
          <Skeleton className="h-64 w-full rounded-xl" />
        </div>
      ) : activeVersion && draftData ? (
        <div className="space-y-6">
          {/* View Tabs */}
          <div className="inline-flex flex-wrap items-center gap-1 rounded-lg border border-border bg-muted/40 p-1 print:hidden">
            <Button
              type="button"
              variant={activeTab === "editor" ? "default" : "ghost"}
              size="sm"
              onClick={() => setActiveTab("editor")}
            >
              <Pencil className="h-3.5 w-3.5" />
              <span>Edit Sections</span>
            </Button>
            <Button
              type="button"
              variant={activeTab === "preview" ? "default" : "ghost"}
              size="sm"
              onClick={() => setActiveTab("preview")}
            >
              <Eye className="h-3.5 w-3.5" />
              <span>Clean Preview</span>
            </Button>
            <Button
              type="button"
              variant={activeTab === "history" ? "default" : "ghost"}
              size="sm"
              onClick={() => setActiveTab("history")}
            >
              <History className="h-3.5 w-3.5" />
              <span>Version History ({state?.versions.length ?? 0})</span>
            </Button>
          </div>

          {activeTab === "editor" ? (
            <ResumeEditor
              data={draftData}
              flags={draftFlags}
              saving={saving}
              onChangeData={setDraftData}
              onChangeFlags={setDraftFlags}
              onSave={(note) => void handleSaveEdits(note)}
            />
          ) : null}

          {activeTab === "preview" ? (
            <ResumePreview data={draftData} versionNumber={activeVersion.version_number} />
          ) : null}

          {activeTab === "history" ? (
            <ResumeVersionHistory
              versions={state?.versions ?? []}
              restoringId={restoringId}
              onRestore={(id) => void handleRestoreVersion(id)}
            />
          ) : null}
        </div>
      ) : (
        <Card>
          <CardContent className="py-12 text-center">
            <p className="text-sm font-medium text-foreground">No master resume uploaded yet</p>
            <p className="mt-1 text-xs text-muted-foreground">
              Upload a real PDF or DOCX resume above to extract, verify, preview, and version your
              structured profile.
            </p>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
