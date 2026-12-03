"use client";

import * as React from "react";
import {
  AlertTriangle,
  Award,
  Briefcase,
  Check,
  Code2,
  FolderGit2,
  GraduationCap,
  Info,
  Plus,
  Save,
  ShieldCheck,
  Trash2,
  User,
} from "lucide-react";

import { SkillTagEditor } from "@/components/resume/skill-tag-editor";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type {
  AchievementItem,
  CertificationItem,
  EducationItem,
  ExperienceItem,
  ProjectItem,
  StructuredResumeData,
  VerificationFlag,
} from "@/lib/api/master-resume";

interface ResumeEditorProps {
  data: StructuredResumeData;
  flags: VerificationFlag[];
  saving: boolean;
  onChangeData: (next: StructuredResumeData) => void;
  onChangeFlags: (next: VerificationFlag[]) => void;
  onSave: (changeNote: string) => void;
}

function linesToHighlights(value: string): string[] {
  return value
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
}

function ExperienceListEditor({
  title,
  description,
  emptyLabel,
  addLabel,
  items,
  onChange,
}: {
  title: string;
  description: string;
  emptyLabel: string;
  addLabel: string;
  items: ExperienceItem[];
  onChange: (next: ExperienceItem[]) => void;
}) {
  const addItem = () => {
    onChange([
      ...items,
      {
        id: crypto.randomUUID(),
        company: "",
        title: "",
        location: null,
        start_date: null,
        end_date: null,
        is_current: false,
        description: null,
        highlights: [],
      },
    ]);
  };

  const updateItem = (id: string, patch: Partial<ExperienceItem>) => {
    onChange(items.map((item) => (item.id === id ? { ...item, ...patch } : item)));
  };

  const removeItem = (id: string) => {
    onChange(items.filter((item) => item.id !== id));
  };

  return (
    <Card>
      <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-2">
            <Briefcase className="h-4 w-4 text-primary" />
            <CardTitle>{title}</CardTitle>
          </div>
          <CardDescription>{description}</CardDescription>
        </div>
        <Button type="button" variant="outline" size="sm" onClick={addItem}>
          <Plus className="h-3.5 w-3.5" />
          <span>{addLabel}</span>
        </Button>
      </CardHeader>

      <CardContent className="space-y-4">
        {items.length === 0 ? (
          <p className="text-sm text-muted-foreground">{emptyLabel}</p>
        ) : (
          items.map((item, idx) => (
            <div key={item.id} className="space-y-3 rounded-lg border border-border p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  Entry #{idx + 1}
                </span>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => removeItem(item.id)}
                  className="text-destructive hover:text-destructive"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  <span>Delete</span>
                </Button>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1">
                  <Label>Role / Title</Label>
                  <Input
                    value={item.title}
                    onChange={(e) => updateItem(item.id, { title: e.target.value })}
                    placeholder="Software Engineer"
                  />
                </div>
                <div className="space-y-1">
                  <Label>Company / Organization</Label>
                  <Input
                    value={item.company}
                    onChange={(e) => updateItem(item.id, { company: e.target.value })}
                    placeholder="Acme Corp"
                  />
                </div>
                <div className="space-y-1">
                  <Label>Location</Label>
                  <Input
                    value={item.location ?? ""}
                    onChange={(e) => updateItem(item.id, { location: e.target.value || null })}
                    placeholder="Remote / New York, NY"
                  />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div className="space-y-1">
                    <Label>Start Date</Label>
                    <Input
                      value={item.start_date ?? ""}
                      onChange={(e) => updateItem(item.id, { start_date: e.target.value || null })}
                      placeholder="Jan 2023"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label>End Date</Label>
                    <Input
                      value={item.is_current ? "Present" : (item.end_date ?? "")}
                      disabled={item.is_current}
                      onChange={(e) => updateItem(item.id, { end_date: e.target.value || null })}
                      placeholder="Dec 2024"
                    />
                  </div>
                </div>
              </div>

              <label className="inline-flex items-center gap-2 text-xs text-muted-foreground cursor-pointer">
                <input
                  type="checkbox"
                  checked={item.is_current}
                  onChange={(e) =>
                    updateItem(item.id, {
                      is_current: e.target.checked,
                      end_date: e.target.checked ? "Present" : null,
                    })
                  }
                  className="rounded border-border"
                />
                <span>Currently working in this role</span>
              </label>

              <div className="space-y-1">
                <Label>Highlights / Bullet Points (one per line)</Label>
                <Textarea
                  value={item.highlights.join("\n")}
                  onChange={(e) =>
                    updateItem(item.id, { highlights: linesToHighlights(e.target.value) })
                  }
                  placeholder="Built scalable FastAPI microservices..."
                />
              </div>
            </div>
          ))
        )}
      </CardContent>
    </Card>
  );
}

export function ResumeEditor({
  data,
  flags,
  saving,
  onChangeData,
  onChangeFlags,
  onSave,
}: ResumeEditorProps) {
  const [changeNote, setChangeNote] = React.useState("Edited master resume sections");

  const unresolvedFlags = flags.filter((f) => !f.resolved);

  const toggleFlagResolved = (flagId: string) => {
    onChangeFlags(
      flags.map((flag) => (flag.id === flagId ? { ...flag, resolved: !flag.resolved } : flag))
    );
  };

  const updatePersonal = (patch: Partial<StructuredResumeData["personal_information"]>) => {
    onChangeData({
      ...data,
      personal_information: { ...data.personal_information, ...patch },
    });
  };

  const addEducation = () => {
    const next: EducationItem = {
      id: crypto.randomUUID(),
      institution: "",
      degree: null,
      field_of_study: null,
      start_date: null,
      end_date: null,
      gpa: null,
      location: null,
      highlights: [],
    };
    onChangeData({ ...data, education: [...data.education, next] });
  };

  const updateEducation = (id: string, patch: Partial<EducationItem>) => {
    onChangeData({
      ...data,
      education: data.education.map((edu) => (edu.id === id ? { ...edu, ...patch } : edu)),
    });
  };

  const removeEducation = (id: string) => {
    onChangeData({ ...data, education: data.education.filter((edu) => edu.id !== id) });
  };

  const addProject = () => {
    const next: ProjectItem = {
      id: crypto.randomUUID(),
      name: "",
      role: null,
      tech_stack: [],
      url: null,
      start_date: null,
      end_date: null,
      description: null,
      highlights: [],
    };
    onChangeData({ ...data, projects: [...data.projects, next] });
  };

  const updateProject = (id: string, patch: Partial<ProjectItem>) => {
    onChangeData({
      ...data,
      projects: data.projects.map((proj) => (proj.id === id ? { ...proj, ...patch } : proj)),
    });
  };

  const removeProject = (id: string) => {
    onChangeData({ ...data, projects: data.projects.filter((proj) => proj.id !== id) });
  };

  const addCertification = () => {
    const next: CertificationItem = {
      id: crypto.randomUUID(),
      name: "",
      issuer: null,
      issue_date: null,
      expiration_date: null,
      credential_id: null,
      credential_url: null,
    };
    onChangeData({ ...data, certifications: [...data.certifications, next] });
  };

  const updateCertification = (id: string, patch: Partial<CertificationItem>) => {
    onChangeData({
      ...data,
      certifications: data.certifications.map((cert) =>
        cert.id === id ? { ...cert, ...patch } : cert
      ),
    });
  };

  const removeCertification = (id: string) => {
    onChangeData({
      ...data,
      certifications: data.certifications.filter((cert) => cert.id !== id),
    });
  };

  const addAchievement = () => {
    const next: AchievementItem = {
      id: crypto.randomUUID(),
      title: "",
      description: null,
      date: null,
    };
    onChangeData({ ...data, achievements: [...data.achievements, next] });
  };

  const updateAchievement = (id: string, patch: Partial<AchievementItem>) => {
    onChangeData({
      ...data,
      achievements: data.achievements.map((ach) => (ach.id === id ? { ...ach, ...patch } : ach)),
    });
  };

  const removeAchievement = (id: string) => {
    onChangeData({
      ...data,
      achievements: data.achievements.filter((ach) => ach.id !== id),
    });
  };

  return (
    <div className="space-y-6">
      {/* Verification Flags */}
      {flags.length > 0 ? (
        <Card className="border-amber-500/30 bg-amber-500/5">
          <CardHeader className="pb-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-amber-600 dark:text-amber-400" />
                <CardTitle>Manual Verification Checklist</CardTitle>
              </div>
              <Badge variant={unresolvedFlags.length > 0 ? "warning" : "success"}>
                {unresolvedFlags.length} pending review
              </Badge>
            </div>
            <CardDescription>
              Uncertain or missing items detected during extraction are flagged below. Never
              fabricated — review and mark verified once confirmed.
            </CardDescription>
          </CardHeader>

          <CardContent className="space-y-2">
            {flags.map((flag) => (
              <Alert
                key={flag.id}
                variant="default"
                className={flag.resolved ? "opacity-60" : undefined}
              >
                {flag.severity === "warning" ? (
                  <AlertTriangle className="h-4 w-4 text-amber-600 dark:text-amber-400" />
                ) : (
                  <Info className="h-4 w-4 text-primary" />
                )}
                <AlertTitle className="flex items-center justify-between gap-2">
                  <span className="capitalize">
                    {flag.section.replaceAll("_", " ")}
                    {flag.field ? ` · ${flag.field}` : ""}
                  </span>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => toggleFlagResolved(flag.id)}
                    className="h-7 px-2 text-xs"
                  >
                    <Check className="h-3.5 w-3.5" />
                    <span>{flag.resolved ? "Verified" : "Mark verified"}</span>
                  </Button>
                </AlertTitle>
                <AlertDescription>{flag.message}</AlertDescription>
              </Alert>
            ))}
          </CardContent>
        </Card>
      ) : null}

      {/* Personal Information */}
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <User className="h-4 w-4 text-primary" />
            <CardTitle>Personal Information</CardTitle>
          </div>
          <CardDescription>Extracted candidate identity and contact links.</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-1">
            <Label htmlFor="mr-full-name">Full Name</Label>
            <Input
              id="mr-full-name"
              value={data.personal_information.full_name ?? ""}
              onChange={(e) => updatePersonal({ full_name: e.target.value || null })}
              placeholder="Jane Doe"
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="mr-email">Email</Label>
            <Input
              id="mr-email"
              type="email"
              value={data.personal_information.email ?? ""}
              onChange={(e) => updatePersonal({ email: e.target.value || null })}
              placeholder="you@example.com"
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="mr-phone">Phone Number</Label>
            <Input
              id="mr-phone"
              value={data.personal_information.phone_number ?? ""}
              onChange={(e) => updatePersonal({ phone_number: e.target.value || null })}
              placeholder="+1 (555) 123-4567"
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="mr-location">Location</Label>
            <Input
              id="mr-location"
              value={data.personal_information.location ?? ""}
              onChange={(e) => updatePersonal({ location: e.target.value || null })}
              placeholder="Austin, TX"
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="mr-linkedin">LinkedIn URL</Label>
            <Input
              id="mr-linkedin"
              value={data.personal_information.linkedin_url ?? ""}
              onChange={(e) => updatePersonal({ linkedin_url: e.target.value || null })}
              placeholder="https://linkedin.com/in/username"
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="mr-github">GitHub URL</Label>
            <Input
              id="mr-github"
              value={data.personal_information.github_url ?? ""}
              onChange={(e) => updatePersonal({ github_url: e.target.value || null })}
              placeholder="https://github.com/username"
            />
          </div>
          <div className="space-y-1 sm:col-span-2">
            <Label htmlFor="mr-portfolio">Portfolio URL</Label>
            <Input
              id="mr-portfolio"
              value={data.personal_information.portfolio_url ?? ""}
              onChange={(e) => updatePersonal({ portfolio_url: e.target.value || null })}
              placeholder="https://portfolio.dev"
            />
          </div>
        </CardContent>
      </Card>

      {/* Professional Summary */}
      <Card>
        <CardHeader>
          <CardTitle>Professional Summary</CardTitle>
          <CardDescription>Overview of your background, focus areas, and impact.</CardDescription>
        </CardHeader>
        <CardContent>
          <Textarea
            value={data.professional_summary ?? ""}
            onChange={(e) =>
              onChangeData({ ...data, professional_summary: e.target.value || null })
            }
            placeholder="Summarize your core experience and strengths..."
            className="min-h-[110px]"
          />
        </CardContent>
      </Card>

      {/* Skills, Languages, Frameworks */}
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <Code2 className="h-4 w-4 text-primary" />
            <CardTitle>Skills, Programming Languages &amp; Frameworks</CardTitle>
          </div>
          <CardDescription>
            Categorized skills extracted from your resume. Add or remove tags anytime.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <SkillTagEditor
            id="mr-languages"
            label="Programming Languages"
            placeholder="Python, TypeScript, Go"
            items={data.programming_languages}
            onChange={(next) => onChangeData({ ...data, programming_languages: next })}
          />
          <SkillTagEditor
            id="mr-frameworks"
            label="Frameworks & Libraries"
            placeholder="React, Next.js, FastAPI, SQLAlchemy"
            items={data.frameworks}
            onChange={(next) => onChangeData({ ...data, frameworks: next })}
          />
          <SkillTagEditor
            id="mr-tech-skills"
            label="Technical Skills & Tools"
            placeholder="PostgreSQL, Redis, Docker, Git"
            items={data.technical_skills}
            onChange={(next) => onChangeData({ ...data, technical_skills: next })}
          />
        </CardContent>
      </Card>

      {/* Work Experience */}
      <ExperienceListEditor
        title="Work Experience"
        description="Full-time roles and employment history."
        emptyLabel="No work experience entries yet."
        addLabel="Add Experience"
        items={data.work_experience}
        onChange={(next) => onChangeData({ ...data, work_experience: next })}
      />

      {/* Internships */}
      <ExperienceListEditor
        title="Internships"
        description="Internship roles and co-op placements."
        emptyLabel="No internship entries yet."
        addLabel="Add Internship"
        items={data.internships}
        onChange={(next) => onChangeData({ ...data, internships: next })}
      />

      {/* Projects */}
      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="flex items-center gap-2">
              <FolderGit2 className="h-4 w-4 text-primary" />
              <CardTitle>Projects</CardTitle>
            </div>
            <CardDescription>Technical projects, architectures, and links.</CardDescription>
          </div>
          <Button type="button" variant="outline" size="sm" onClick={addProject}>
            <Plus className="h-3.5 w-3.5" />
            <span>Add Project</span>
          </Button>
        </CardHeader>

        <CardContent className="space-y-4">
          {data.projects.length === 0 ? (
            <p className="text-sm text-muted-foreground">No project entries yet.</p>
          ) : (
            data.projects.map((project, idx) => (
              <div key={project.id} className="space-y-3 rounded-lg border border-border p-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                    Project #{idx + 1}
                  </span>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => removeProject(project.id)}
                    className="text-destructive hover:text-destructive"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    <span>Delete</span>
                  </Button>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-1">
                    <Label>Project Name</Label>
                    <Input
                      value={project.name}
                      onChange={(e) => updateProject(project.id, { name: e.target.value })}
                      placeholder="Ruru Assistant"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label>Repository / Demo URL</Label>
                    <Input
                      value={project.url ?? ""}
                      onChange={(e) => updateProject(project.id, { url: e.target.value || null })}
                      placeholder="https://github.com/..."
                    />
                  </div>
                </div>

                <SkillTagEditor
                  id={`project-stack-${project.id}`}
                  label="Tech Stack"
                  placeholder="Next.js, FastAPI, PostgreSQL"
                  items={project.tech_stack}
                  onChange={(next) => updateProject(project.id, { tech_stack: next })}
                />

                <div className="space-y-1">
                  <Label>Highlights (one per line)</Label>
                  <Textarea
                    value={project.highlights.join("\n")}
                    onChange={(e) =>
                      updateProject(project.id, { highlights: linesToHighlights(e.target.value) })
                    }
                    placeholder="Designed modular architecture..."
                  />
                </div>
              </div>
            ))
          )}
        </CardContent>
      </Card>

      {/* Education */}
      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="flex items-center gap-2">
              <GraduationCap className="h-4 w-4 text-primary" />
              <CardTitle>Education</CardTitle>
            </div>
            <CardDescription>Degrees, institutions, dates, and GPAs.</CardDescription>
          </div>
          <Button type="button" variant="outline" size="sm" onClick={addEducation}>
            <Plus className="h-3.5 w-3.5" />
            <span>Add Education</span>
          </Button>
        </CardHeader>

        <CardContent className="space-y-4">
          {data.education.length === 0 ? (
            <p className="text-sm text-muted-foreground">No education entries yet.</p>
          ) : (
            data.education.map((edu, idx) => (
              <div key={edu.id} className="space-y-3 rounded-lg border border-border p-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                    Education #{idx + 1}
                  </span>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => removeEducation(edu.id)}
                    className="text-destructive hover:text-destructive"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    <span>Delete</span>
                  </Button>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-1">
                    <Label>Institution</Label>
                    <Input
                      value={edu.institution}
                      onChange={(e) => updateEducation(edu.id, { institution: e.target.value })}
                      placeholder="University Name"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label>Degree</Label>
                    <Input
                      value={edu.degree ?? ""}
                      onChange={(e) => updateEducation(edu.id, { degree: e.target.value || null })}
                      placeholder="B.S. in Computer Science"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label>Start Date</Label>
                    <Input
                      value={edu.start_date ?? ""}
                      onChange={(e) =>
                        updateEducation(edu.id, { start_date: e.target.value || null })
                      }
                      placeholder="2020"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label>End Date</Label>
                    <Input
                      value={edu.end_date ?? ""}
                      onChange={(e) =>
                        updateEducation(edu.id, { end_date: e.target.value || null })
                      }
                      placeholder="2024"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label>GPA (optional)</Label>
                    <Input
                      value={edu.gpa ?? ""}
                      onChange={(e) => updateEducation(edu.id, { gpa: e.target.value || null })}
                      placeholder="3.8 / 4.0"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label>Location (optional)</Label>
                    <Input
                      value={edu.location ?? ""}
                      onChange={(e) =>
                        updateEducation(edu.id, { location: e.target.value || null })
                      }
                      placeholder="Boston, MA"
                    />
                  </div>
                </div>
              </div>
            ))
          )}
        </CardContent>
      </Card>

      {/* Certifications & Achievements */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <Award className="h-4 w-4 text-primary" />
                <CardTitle>Certifications</CardTitle>
              </div>
              <CardDescription>Professional licenses &amp; credentials.</CardDescription>
            </div>
            <Button type="button" variant="outline" size="sm" onClick={addCertification}>
              <Plus className="h-3.5 w-3.5" />
              <span>Add</span>
            </Button>
          </CardHeader>
          <CardContent className="space-y-3">
            {data.certifications.length === 0 ? (
              <p className="text-sm text-muted-foreground">No certifications added yet.</p>
            ) : (
              data.certifications.map((cert) => (
                <div key={cert.id} className="space-y-2 rounded-lg border border-border p-3">
                  <div className="flex items-center justify-between gap-2">
                    <Input
                      value={cert.name}
                      onChange={(e) => updateCertification(cert.id, { name: e.target.value })}
                      placeholder="Certification Name"
                    />
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      onClick={() => removeCertification(cert.id)}
                      aria-label="Delete certification"
                    >
                      <Trash2 className="h-3.5 w-3.5 text-destructive" />
                    </Button>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <Input
                      value={cert.issuer ?? ""}
                      onChange={(e) =>
                        updateCertification(cert.id, { issuer: e.target.value || null })
                      }
                      placeholder="Issuer"
                    />
                    <Input
                      value={cert.issue_date ?? ""}
                      onChange={(e) =>
                        updateCertification(cert.id, { issue_date: e.target.value || null })
                      }
                      placeholder="Date"
                    />
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <Award className="h-4 w-4 text-primary" />
                <CardTitle>Achievements</CardTitle>
              </div>
              <CardDescription>Honors, awards, and publications.</CardDescription>
            </div>
            <Button type="button" variant="outline" size="sm" onClick={addAchievement}>
              <Plus className="h-3.5 w-3.5" />
              <span>Add</span>
            </Button>
          </CardHeader>
          <CardContent className="space-y-3">
            {data.achievements.length === 0 ? (
              <p className="text-sm text-muted-foreground">No achievements added yet.</p>
            ) : (
              data.achievements.map((ach) => (
                <div key={ach.id} className="space-y-2 rounded-lg border border-border p-3">
                  <div className="flex items-center justify-between gap-2">
                    <Input
                      value={ach.title}
                      onChange={(e) => updateAchievement(ach.id, { title: e.target.value })}
                      placeholder="Achievement title"
                    />
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      onClick={() => removeAchievement(ach.id)}
                      aria-label="Delete achievement"
                    >
                      <Trash2 className="h-3.5 w-3.5 text-destructive" />
                    </Button>
                  </div>
                  <Input
                    value={ach.description ?? ""}
                    onChange={(e) =>
                      updateAchievement(ach.id, { description: e.target.value || null })
                    }
                    placeholder="Optional details or date"
                  />
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>

      {/* Save Bar */}
      <Card>
        <CardContent className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex-1 space-y-1">
            <Label htmlFor="mr-change-note" className="text-xs text-muted-foreground">
              Version change note
            </Label>
            <Input
              id="mr-change-note"
              value={changeNote}
              onChange={(e) => setChangeNote(e.target.value)}
              placeholder="Describe what you updated"
            />
          </div>
          <Button
            type="button"
            onClick={() => onSave(changeNote)}
            disabled={saving}
            className="sm:mt-5"
          >
            <Save className="h-4 w-4" />
            <span>{saving ? "Saving version..." : "Save Master Resume"}</span>
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}
