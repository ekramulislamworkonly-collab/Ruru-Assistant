"use client";

import { ExternalLink, Mail, MapPin, Phone, Printer } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import type { ExperienceItem, StructuredResumeData } from "@/lib/api/master-resume";

const DEFAULT_SECTION_ORDER = [
  "professional_summary",
  "skills",
  "work_experience",
  "internships",
  "projects",
  "education",
  "certifications",
  "achievements",
];

interface ResumePreviewProps {
  data: StructuredResumeData;
  versionNumber?: number;
  sectionOrder?: string[];
  previewLabel?: string;
  templateName?: "ats_classic" | "ats_modern";
}

function formatDateRange(start?: string | null, end?: string | null, isCurrent?: boolean) {
  const s = start?.trim();
  const e = isCurrent ? "Present" : end?.trim();
  if (s && e) return `${s} – ${e}`;
  return s || e || "";
}

function ExperiencePreviewSection({
  title,
  items,
}: {
  title: string;
  items: ExperienceItem[];
}) {
  if (items.length === 0) return null;

  return (
    <section className="space-y-3">
      <h2 className="text-xs font-bold uppercase tracking-wider text-primary">{title}</h2>
      <div className="space-y-4">
        {items.map((item) => {
          const range = formatDateRange(item.start_date, item.end_date, item.is_current);
          return (
            <div key={item.id} className="space-y-1">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <div>
                  <span className="font-semibold text-foreground">{item.title || "Role"}</span>
                  {item.company ? (
                    <span className="text-sm text-muted-foreground"> · {item.company}</span>
                  ) : null}
                  {item.location ? (
                    <span className="text-xs text-muted-foreground"> ({item.location})</span>
                  ) : null}
                </div>
                {range ? <span className="text-xs text-muted-foreground">{range}</span> : null}
              </div>
              {item.description ? (
                <p className="text-sm text-muted-foreground">{item.description}</p>
              ) : null}
              {item.highlights.length > 0 ? (
                <ul className="list-disc space-y-1 pl-5 text-sm text-foreground/90">
                  {item.highlights.map((bullet, idx) => (
                    <li key={`${item.id}-h-${idx}`}>{bullet}</li>
                  ))}
                </ul>
              ) : null}
            </div>
          );
        })}
      </div>
    </section>
  );
}

export function ResumePreview({
  data,
  versionNumber,
  sectionOrder,
  previewLabel,
  templateName = "ats_modern",
}: ResumePreviewProps) {
  const info = data.personal_information;
  const hasAnySkills =
    data.programming_languages.length > 0 ||
    data.frameworks.length > 0 ||
    data.technical_skills.length > 0;

  const normalizedOrder = [
    ...(sectionOrder ?? []).filter((key) => DEFAULT_SECTION_ORDER.includes(key)),
    ...DEFAULT_SECTION_ORDER.filter((key) => !(sectionOrder ?? []).includes(key)),
  ];

  const sectionNodes: Record<string, React.ReactNode> = {
    professional_summary: data.professional_summary ? (
      <section key="professional_summary" className="space-y-1.5">
        <h2 className="text-xs font-bold uppercase tracking-wider text-primary">
          Professional Summary
        </h2>
        <p className="text-sm leading-relaxed text-foreground/90">
          {data.professional_summary}
        </p>
      </section>
    ) : null,
    skills: hasAnySkills ? (
      <section key="skills" className="space-y-2.5">
        <h2 className="text-xs font-bold uppercase tracking-wider text-primary">
          Skills &amp; Technologies
        </h2>
        <div className="space-y-2 text-sm">
          {data.programming_languages.length > 0 ? (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="mr-1 text-xs font-semibold text-muted-foreground">
                Languages:
              </span>
              {data.programming_languages.map((lang) => (
                <Badge key={lang} variant="secondary">
                  {lang}
                </Badge>
              ))}
            </div>
          ) : null}
          {data.frameworks.length > 0 ? (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="mr-1 text-xs font-semibold text-muted-foreground">
                Frameworks:
              </span>
              {data.frameworks.map((fw) => (
                <Badge key={fw} variant="secondary">
                  {fw}
                </Badge>
              ))}
            </div>
          ) : null}
          {data.technical_skills.length > 0 ? (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="mr-1 text-xs font-semibold text-muted-foreground">
                Technical Skills:
              </span>
              {data.technical_skills.map((skill) => (
                <Badge key={skill} variant="outline">
                  {skill}
                </Badge>
              ))}
            </div>
          ) : null}
        </div>
      </section>
    ) : null,
    work_experience: (
      <ExperiencePreviewSection
        key="work_experience"
        title="Work Experience"
        items={data.work_experience}
      />
    ),
    internships: (
      <ExperiencePreviewSection
        key="internships"
        title="Internships"
        items={data.internships}
      />
    ),
    projects:
      data.projects.length > 0 ? (
        <section key="projects" className="space-y-3">
          <h2 className="text-xs font-bold uppercase tracking-wider text-primary">Projects</h2>
          <div className="space-y-4">
            {data.projects.map((project) => {
              const range = formatDateRange(project.start_date, project.end_date);
              return (
                <div key={project.id} className="space-y-1">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-foreground">{project.name}</span>
                      {project.role ? (
                        <span className="text-xs text-muted-foreground">({project.role})</span>
                      ) : null}
                      {project.url ? (
                        <a
                          href={project.url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-xs text-primary hover:underline"
                        >
                          <span>Link</span>
                          <ExternalLink className="h-3 w-3" />
                        </a>
                      ) : null}
                    </div>
                    {range ? (
                      <span className="text-xs text-muted-foreground">{range}</span>
                    ) : null}
                  </div>
                  {project.tech_stack.length > 0 ? (
                    <div className="flex flex-wrap gap-1 pt-0.5">
                      {project.tech_stack.map((tech) => (
                        <Badge key={tech} variant="outline" className="text-[11px]">
                          {tech}
                        </Badge>
                      ))}
                    </div>
                  ) : null}
                  {project.description ? (
                    <p className="text-sm text-muted-foreground">{project.description}</p>
                  ) : null}
                  {project.highlights.length > 0 ? (
                    <ul className="list-disc space-y-1 pl-5 text-sm text-foreground/90">
                      {project.highlights.map((bullet, idx) => (
                        <li key={`${project.id}-h-${idx}`}>{bullet}</li>
                      ))}
                    </ul>
                  ) : null}
                </div>
              );
            })}
          </div>
        </section>
      ) : null,
    education:
      data.education.length > 0 ? (
        <section key="education" className="space-y-3">
          <h2 className="text-xs font-bold uppercase tracking-wider text-primary">Education</h2>
          <div className="space-y-3">
            {data.education.map((edu) => {
              const range = formatDateRange(edu.start_date, edu.end_date);
              return (
                <div key={edu.id} className="space-y-0.5">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <div>
                      <span className="font-semibold text-foreground">{edu.institution}</span>
                      {edu.degree ? (
                        <span className="text-sm text-muted-foreground">
                          {" "}
                          · {edu.degree}
                          {edu.field_of_study ? ` in ${edu.field_of_study}` : ""}
                        </span>
                      ) : null}
                    </div>
                    {range ? (
                      <span className="text-xs text-muted-foreground">{range}</span>
                    ) : null}
                  </div>
                  <div className="flex flex-wrap gap-3 text-xs text-muted-foreground">
                    {edu.location ? <span>{edu.location}</span> : null}
                    {edu.gpa ? <span>GPA: {edu.gpa}</span> : null}
                  </div>
                  {edu.highlights.length > 0 ? (
                    <ul className="list-disc space-y-1 pl-5 pt-1 text-sm text-foreground/90">
                      {edu.highlights.map((bullet, idx) => (
                        <li key={`${edu.id}-h-${idx}`}>{bullet}</li>
                      ))}
                    </ul>
                  ) : null}
                </div>
              );
            })}
          </div>
        </section>
      ) : null,
    certifications:
      data.certifications.length > 0 ? (
        <section key="certifications" className="space-y-2">
          <h2 className="text-xs font-bold uppercase tracking-wider text-primary">
            Certifications
          </h2>
          <ul className="space-y-1.5 text-sm">
            {data.certifications.map((cert) => (
              <li key={cert.id} className="flex flex-wrap items-baseline justify-between gap-2">
                <span>
                  <span className="font-medium text-foreground">{cert.name}</span>
                  {cert.issuer ? (
                    <span className="text-muted-foreground"> · {cert.issuer}</span>
                  ) : null}
                </span>
                {cert.issue_date ? (
                  <span className="text-xs text-muted-foreground">{cert.issue_date}</span>
                ) : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null,
    achievements:
      data.achievements.length > 0 ? (
        <section key="achievements" className="space-y-2">
          <h2 className="text-xs font-bold uppercase tracking-wider text-primary">
            Achievements
          </h2>
          <ul className="list-disc space-y-1.5 pl-5 text-sm text-foreground/90">
            {data.achievements.map((ach) => (
              <li key={ach.id}>
                <span className="font-medium text-foreground">{ach.title}</span>
                {ach.description ? (
                  <span className="text-muted-foreground"> — {ach.description}</span>
                ) : null}
                {ach.date ? (
                  <span className="text-xs text-muted-foreground"> ({ach.date})</span>
                ) : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null,
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between print:hidden">
        <p className="text-xs text-muted-foreground">
          {previewLabel ??
            (versionNumber ? `Previewing Master Resume v${versionNumber}` : "Master Resume Preview")}
        </p>
        <Button type="button" variant="outline" size="sm" onClick={() => window.print()}>
          <Printer className="h-3.5 w-3.5" />
          <span>Print / Save PDF</span>
        </Button>
      </div>

      <Card
        className={`mx-auto max-w-4xl border-border bg-card shadow-sm print:border-0 print:shadow-none ${
          templateName === "ats_classic" ? "font-serif" : ""
        }`}
      >
        <CardContent className="space-y-6 p-6 sm:p-10">
          {/* Header */}
          <header className="space-y-3">
            <h1 className="text-2xl font-bold tracking-tight text-foreground sm:text-3xl">
              {info.full_name || "Unnamed Candidate"}
            </h1>

            <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-muted-foreground">
              {info.email ? (
                <span className="inline-flex items-center gap-1.5">
                  <Mail className="h-3.5 w-3.5 text-primary" />
                  {info.email}
                </span>
              ) : null}
              {info.phone_number ? (
                <span className="inline-flex items-center gap-1.5">
                  <Phone className="h-3.5 w-3.5 text-primary" />
                  {info.phone_number}
                </span>
              ) : null}
              {info.location ? (
                <span className="inline-flex items-center gap-1.5">
                  <MapPin className="h-3.5 w-3.5 text-primary" />
                  {info.location}
                </span>
              ) : null}
              {info.linkedin_url ? (
                <a
                  href={info.linkedin_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-primary hover:underline"
                >
                  <span>LinkedIn</span>
                  <ExternalLink className="h-3 w-3" />
                </a>
              ) : null}
              {info.github_url ? (
                <a
                  href={info.github_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-primary hover:underline"
                >
                  <span>GitHub</span>
                  <ExternalLink className="h-3 w-3" />
                </a>
              ) : null}
              {info.portfolio_url ? (
                <a
                  href={info.portfolio_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-primary hover:underline"
                >
                  <span>Portfolio</span>
                  <ExternalLink className="h-3 w-3" />
                </a>
              ) : null}
            </div>
          </header>

          <Separator />

          {normalizedOrder.map((key) => sectionNodes[key] ?? null)}
        </CardContent>
      </Card>
    </div>
  );
}
