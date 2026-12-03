import html
from io import BytesIO

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor
import pymupdf

from app.schemas.resume import ExperienceItem, StructuredResumeData

DEFAULT_SECTION_ORDER = [
    "professional_summary",
    "skills",
    "work_experience",
    "internships",
    "projects",
    "education",
    "certifications",
    "achievements",
]


def _format_dates(start: str | None, end: str | None, is_current: bool = False) -> str:
    s = (start or "").strip()
    e = "Present" if is_current else (end or "").strip()
    if s and e:
        return f"{s} - {e}"
    return s or e


def _normalize_section_order(section_order: list[str] | None) -> list[str]:
    valid = [s for s in (section_order or []) if s in DEFAULT_SECTION_ORDER]
    for section in DEFAULT_SECTION_ORDER:
        if section not in valid:
            valid.append(section)
    return valid


def _render_resume_html(
    data: StructuredResumeData,
    section_order: list[str],
    template_name: str,
) -> str:
    """Build single-column, ATS-parseable HTML for PyMuPDF Story PDF rendering."""
    accent = "#1e293b" if template_name == "ats_classic" else "#312e81"
    font_family = "Times, serif" if template_name == "ats_classic" else "Helvetica, sans-serif"

    info = data.personal_information
    contact_parts = [
        p
        for p in (
            info.location,
            info.phone_number,
            info.email,
            info.linkedin_url,
            info.github_url,
            info.portfolio_url,
        )
        if p
    ]

    sections_html: list[str] = []

    def add_experience_section(heading: str, items: list[ExperienceItem]) -> None:
        if not items:
            return
        blocks = [f"<h2>{html.escape(heading)}</h2>"]
        for item in items:
            dates = _format_dates(item.start_date, item.end_date, item.is_current)
            title_parts = [p for p in (item.title, item.company, item.location) if p]
            header_line = " | ".join(html.escape(p) for p in title_parts)
            if dates:
                header_line += f" <span class='dates'>({html.escape(dates)})</span>"
            blocks.append(f"<p class='entry-title'>{header_line}</p>")
            if item.description:
                blocks.append(f"<p>{html.escape(item.description)}</p>")
            if item.highlights:
                lis = "".join(f"<li>{html.escape(b)}</li>" for b in item.highlights)
                blocks.append(f"<ul>{lis}</ul>")
        sections_html.append("".join(blocks))

    for sec in _normalize_section_order(section_order):
        if sec == "professional_summary" and data.professional_summary:
            sections_html.append(
                f"<h2>PROFESSIONAL SUMMARY</h2><p>{html.escape(data.professional_summary)}</p>"
            )
        elif sec == "skills":
            skill_lines: list[str] = []
            if data.programming_languages:
                skill_lines.append(
                    f"<p><strong>Programming Languages:</strong> {html.escape(', '.join(data.programming_languages))}</p>"
                )
            if data.frameworks:
                skill_lines.append(
                    f"<p><strong>Frameworks &amp; Libraries:</strong> {html.escape(', '.join(data.frameworks))}</p>"
                )
            if data.technical_skills:
                skill_lines.append(
                    f"<p><strong>Technical Skills:</strong> {html.escape(', '.join(data.technical_skills))}</p>"
                )
            if skill_lines:
                sections_html.append(f"<h2>SKILLS</h2>{''.join(skill_lines)}")
        elif sec == "work_experience":
            add_experience_section("WORK EXPERIENCE", data.work_experience)
        elif sec == "internships":
            add_experience_section("INTERNSHIPS", data.internships)
        elif sec == "projects" and data.projects:
            blocks = ["<h2>PROJECTS</h2>"]
            for proj in data.projects:
                header_parts = [proj.name]
                if proj.role:
                    header_parts.append(proj.role)
                if proj.url:
                    header_parts.append(proj.url)
                dates = _format_dates(proj.start_date, proj.end_date)
                line = " | ".join(html.escape(p) for p in header_parts if p)
                if dates:
                    line += f" <span class='dates'>({html.escape(dates)})</span>"
                blocks.append(f"<p class='entry-title'>{line}</p>")
                if proj.tech_stack:
                    blocks.append(
                        f"<p><em>Technologies:</em> {html.escape(', '.join(proj.tech_stack))}</p>"
                    )
                if proj.description:
                    blocks.append(f"<p>{html.escape(proj.description)}</p>")
                if proj.highlights:
                    lis = "".join(f"<li>{html.escape(b)}</li>" for b in proj.highlights)
                    blocks.append(f"<ul>{lis}</ul>")
            sections_html.append("".join(blocks))
        elif sec == "education" and data.education:
            blocks = ["<h2>EDUCATION</h2>"]
            for edu in data.education:
                degree_text = edu.degree or ""
                if edu.field_of_study:
                    degree_text = f"{degree_text} in {edu.field_of_study}".strip()
                parts = [p for p in (edu.institution, degree_text, edu.location) if p]
                dates = _format_dates(edu.start_date, edu.end_date)
                line = " | ".join(html.escape(p) for p in parts)
                if dates:
                    line += f" <span class='dates'>({html.escape(dates)})</span>"
                if edu.gpa:
                    line += f" | GPA: {html.escape(edu.gpa)}"
                blocks.append(f"<p class='entry-title'>{line}</p>")
                if edu.highlights:
                    lis = "".join(f"<li>{html.escape(b)}</li>" for b in edu.highlights)
                    blocks.append(f"<ul>{lis}</ul>")
            sections_html.append("".join(blocks))
        elif sec == "certifications" and data.certifications:
            lis = []
            for cert in data.certifications:
                parts = [p for p in (cert.name, cert.issuer, cert.issue_date) if p]
                lis.append(f"<li>{html.escape(' | '.join(parts))}</li>")
            sections_html.append(f"<h2>CERTIFICATIONS</h2><ul>{''.join(lis)}</ul>")
        elif sec == "achievements" and data.achievements:
            lis = []
            for ach in data.achievements:
                parts = [p for p in (ach.title, ach.description, ach.date) if p]
                lis.append(f"<li>{html.escape(' - '.join(parts))}</li>")
            sections_html.append(f"<h2>ACHIEVEMENTS</h2><ul>{''.join(lis)}</ul>")

    return f"""<!DOCTYPE html>
<html>
<head>
<style>
body {{
  font-family: {font_family};
  font-size: 10pt;
  line-height: 1.38;
  color: #111827;
  margin: 0;
}}
h1 {{
  font-size: 18pt;
  margin: 0 0 4pt 0;
  color: {accent};
  letter-spacing: 0.3pt;
}}
.contact {{
  font-size: 9pt;
  color: #374151;
  margin: 0 0 10pt 0;
  padding-bottom: 6pt;
  border-bottom: 1pt solid {accent};
}}
h2 {{
  font-size: 10.5pt;
  margin: 11pt 0 4pt 0;
  padding-bottom: 2pt;
  border-bottom: 0.75pt solid #cbd5e1;
  color: {accent};
  letter-spacing: 0.6pt;
}}
p {{
  margin: 0 0 4pt 0;
}}
.entry-title {{
  font-weight: bold;
  margin: 5pt 0 2pt 0;
}}
.dates {{
  font-weight: normal;
  color: #4b5563;
}}
ul {{
  margin: 2pt 0 5pt 14pt;
  padding: 0;
}}
li {{
  margin: 0 0 2pt 0;
}}
</style>
</head>
<body>
<h1>{html.escape(info.full_name or 'Candidate Resume')}</h1>
<p class="contact">{html.escape(' | '.join(contact_parts))}</p>
{''.join(sections_html)}
</body>
</html>"""


def render_resume_pdf(
    data: StructuredResumeData,
    section_order: list[str] | None = None,
    template_name: str = "ats_classic",
) -> bytes:
    """Generate an ATS-friendly single-column PDF resume using PyMuPDF Story."""
    normalized_order = _normalize_section_order(section_order)
    html_doc = _render_resume_html(data, normalized_order, template_name)

    story = pymupdf.Story(html=html_doc)
    buffer = BytesIO()
    writer = pymupdf.DocumentWriter(buffer)

    mediabox = pymupdf.paper_rect("letter")
    where = mediabox + (42, 42, -42, -42)  # Clean 0.58-inch margins

    more = True
    while more:
        device = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(device, None)
        writer.end_page()

    writer.close()
    return buffer.getvalue()


def render_resume_docx(
    data: StructuredResumeData,
    section_order: list[str] | None = None,
    template_name: str = "ats_classic",
) -> bytes:
    """Generate an ATS-friendly single-column DOCX resume using python-docx (no tables/graphics)."""
    normalized_order = _normalize_section_order(section_order)
    document = docx.Document()

    for section in document.sections:
        section.top_margin = Inches(0.6)
        section.bottom_margin = Inches(0.6)
        section.left_margin = Inches(0.65)
        section.right_margin = Inches(0.65)

    font_name = "Georgia" if template_name == "ats_classic" else "Calibri"
    accent_rgb = RGBColor(30, 41, 59) if template_name == "ats_classic" else RGBColor(49, 46, 129)

    normal_style = document.styles["Normal"]
    normal_style.font.name = font_name
    normal_style.font.size = Pt(10.5)

    info = data.personal_information
    name_para = document.add_paragraph()
    name_para.alignment = WD_ALIGN_PARAGRAPH.LEFT
    name_para.paragraph_format.space_after = Pt(2)
    name_run = name_para.add_run(info.full_name or "Candidate Resume")
    name_run.bold = True
    name_run.font.size = Pt(18)
    name_run.font.name = font_name
    name_run.font.color.rgb = accent_rgb

    contact_parts = [
        p
        for p in (
            info.location,
            info.phone_number,
            info.email,
            info.linkedin_url,
            info.github_url,
            info.portfolio_url,
        )
        if p
    ]
    if contact_parts:
        c_para = document.add_paragraph(" | ".join(contact_parts))
        c_para.paragraph_format.space_after = Pt(8)
        for run in c_para.runs:
            run.font.size = Pt(9.5)
            run.font.name = font_name
            run.font.color.rgb = RGBColor(75, 85, 99)

    def add_heading(title: str) -> None:
        p = document.add_paragraph()
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.keep_with_next = True
        r = p.add_run(title)
        r.bold = True
        r.font.size = Pt(11)
        r.font.name = font_name
        r.font.color.rgb = accent_rgb

    def add_bullet(text: str) -> None:
        p = document.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(text)
        r.font.size = Pt(10)
        r.font.name = font_name

    def add_experience_block(heading: str, items: list[ExperienceItem]) -> None:
        if not items:
            return
        add_heading(heading)
        for item in items:
            dates = _format_dates(item.start_date, item.end_date, item.is_current)
            title_parts = [p for p in (item.title, item.company, item.location) if p]
            line = " | ".join(title_parts) + (f" ({dates})" if dates else "")
            p = document.add_paragraph()
            p.paragraph_format.space_before = Pt(3)
            p.paragraph_format.space_after = Pt(2)
            r = p.add_run(line)
            r.bold = True
            r.font.size = Pt(10.5)
            r.font.name = font_name
            if item.description:
                dp = document.add_paragraph(item.description)
                dp.paragraph_format.space_after = Pt(2)
            for bullet in item.highlights:
                add_bullet(bullet)

    for sec in normalized_order:
        if sec == "professional_summary" and data.professional_summary:
            add_heading("PROFESSIONAL SUMMARY")
            p = document.add_paragraph(data.professional_summary)
            p.paragraph_format.space_after = Pt(4)
        elif sec == "skills":
            has_skills = bool(
                data.programming_languages or data.frameworks or data.technical_skills
            )
            if has_skills:
                add_heading("SKILLS")
                for label, vals in (
                    ("Programming Languages", data.programming_languages),
                    ("Frameworks & Libraries", data.frameworks),
                    ("Technical Skills", data.technical_skills),
                ):
                    if vals:
                        sp = document.add_paragraph()
                        sp.paragraph_format.space_after = Pt(2)
                        lr = sp.add_run(f"{label}: ")
                        lr.bold = True
                        lr.font.size = Pt(10)
                        vr = sp.add_run(", ".join(vals))
                        vr.font.size = Pt(10)
        elif sec == "work_experience":
            add_experience_block("WORK EXPERIENCE", data.work_experience)
        elif sec == "internships":
            add_experience_block("INTERNSHIPS", data.internships)
        elif sec == "projects" and data.projects:
            add_heading("PROJECTS")
            for proj in data.projects:
                parts = [p for p in (proj.name, proj.role, proj.url) if p]
                dates = _format_dates(proj.start_date, proj.end_date)
                line = " | ".join(parts) + (f" ({dates})" if dates else "")
                p = document.add_paragraph()
                p.paragraph_format.space_before = Pt(3)
                p.paragraph_format.space_after = Pt(2)
                r = p.add_run(line)
                r.bold = True
                r.font.size = Pt(10.5)
                if proj.tech_stack:
                    tp = document.add_paragraph(f"Technologies: {', '.join(proj.tech_stack)}")
                    tp.paragraph_format.space_after = Pt(2)
                if proj.description:
                    dp = document.add_paragraph(proj.description)
                    dp.paragraph_format.space_after = Pt(2)
                for bullet in proj.highlights:
                    add_bullet(bullet)
        elif sec == "education" and data.education:
            add_heading("EDUCATION")
            for edu in data.education:
                degree_text = edu.degree or ""
                if edu.field_of_study:
                    degree_text = f"{degree_text} in {edu.field_of_study}".strip()
                parts = [p for p in (edu.institution, degree_text, edu.location) if p]
                dates = _format_dates(edu.start_date, edu.end_date)
                line = " | ".join(parts) + (f" ({dates})" if dates else "")
                if edu.gpa:
                    line += f" | GPA: {edu.gpa}"
                p = document.add_paragraph()
                p.paragraph_format.space_after = Pt(2)
                r = p.add_run(line)
                r.bold = True
                r.font.size = Pt(10)
                for bullet in edu.highlights:
                    add_bullet(bullet)
        elif sec == "certifications" and data.certifications:
            add_heading("CERTIFICATIONS")
            for cert in data.certifications:
                parts = [p for p in (cert.name, cert.issuer, cert.issue_date) if p]
                add_bullet(" | ".join(parts))
        elif sec == "achievements" and data.achievements:
            add_heading("ACHIEVEMENTS")
            for ach in data.achievements:
                parts = [p for p in (ach.title, ach.description, ach.date) if p]
                add_bullet(" - ".join(parts))

    out = BytesIO()
    document.save(out)
    return out.getvalue()
