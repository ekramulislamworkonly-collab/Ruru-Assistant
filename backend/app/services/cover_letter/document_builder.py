from datetime import datetime, timezone
import html
from io import BytesIO

import docx
from docx.shared import Inches, Pt, RGBColor
import pymupdf

from app.schemas.cover_letter import CoverLetterCandidateHeader


def _render_cover_letter_html(
    candidate: CoverLetterCandidateHeader,
    company_name: str,
    job_title: str,
    subject_line: str,
    salutation: str,
    body_paragraphs: list[str],
    closing: str,
    signature: str,
    date_label: str,
) -> str:
    """Build clean single-column business letter HTML for PyMuPDF Story PDF export."""
    contact_parts = [
        p
        for p in (
            candidate.location,
            candidate.phone_number,
            candidate.email,
            candidate.linkedin_url,
            candidate.github_url,
            candidate.portfolio_url,
        )
        if p
    ]

    paragraphs_html = "".join(
        f"<p class='body'>{html.escape(p)}</p>" for p in body_paragraphs if p.strip()
    )

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  body {{
    font-family: Helvetica, sans-serif;
    font-size: 10.5pt;
    line-height: 1.5;
    color: #111827;
  }}
  h1 {{
    font-size: 16pt;
    margin: 0 0 4pt 0;
    color: #0f172a;
  }}
  .contact {{
    font-size: 9pt;
    color: #475569;
    margin: 0 0 12pt 0;
    padding-bottom: 8pt;
    border-bottom: 1.2pt solid #cbd5e1;
  }}
  .meta {{
    font-size: 9.8pt;
    color: #334155;
    margin: 0 0 12pt 0;
  }}
  .subject {{
    font-size: 10.5pt;
    font-weight: bold;
    color: #0f172a;
    margin: 0 0 12pt 0;
  }}
  .salutation {{
    margin: 0 0 10pt 0;
  }}
  p.body {{
    margin: 0 0 10pt 0;
  }}
  .closing {{
    margin: 14pt 0 6pt 0;
  }}
  .signature {{
    font-weight: bold;
    color: #0f172a;
    margin: 0;
  }}
</style>
</head>
<body>
  <h1>{html.escape(candidate.full_name)}</h1>
  <div class="contact">{html.escape(" | ".join(contact_parts))}</div>
  <div class="meta">
    <div>{html.escape(date_label)}</div>
    <div>Hiring Team — {html.escape(company_name)}</div>
    <div>Role: {html.escape(job_title)}</div>
  </div>
  <div class="subject">Subject: {html.escape(subject_line)}</div>
  <div class="salutation">{html.escape(salutation)}</div>
  {paragraphs_html}
  <div class="closing">{html.escape(closing)}</div>
  <div class="signature">{html.escape(signature)}</div>
</body>
</html>"""


def render_cover_letter_pdf(
    candidate: CoverLetterCandidateHeader,
    company_name: str,
    job_title: str,
    subject_line: str,
    salutation: str,
    body_paragraphs: list[str],
    closing: str,
    signature: str,
    date_label: str | None = None,
) -> bytes:
    """Render cover letter as clean single-column PDF using PyMuPDF Story."""
    resolved_date = date_label or datetime.now(timezone.utc).strftime("%B %d, %Y")
    html_str = _render_cover_letter_html(
        candidate=candidate,
        company_name=company_name,
        job_title=job_title,
        subject_line=subject_line,
        salutation=salutation,
        body_paragraphs=body_paragraphs,
        closing=closing,
        signature=signature,
        date_label=resolved_date,
    )

    story = pymupdf.Story(html=html_str)
    writer = pymupdf.DocumentWriter
    buffer = BytesIO()
    mediabox = pymupdf.paper_rect("letter")
    where = mediabox + (54, 54, -54, -54)

    doc_writer = writer(buffer)
    more = True
    while more:
        dev = doc_writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev, None)
        doc_writer.end_page()
    doc_writer.close()
    return buffer.getvalue()


def render_cover_letter_docx(
    candidate: CoverLetterCandidateHeader,
    company_name: str,
    job_title: str,
    subject_line: str,
    salutation: str,
    body_paragraphs: list[str],
    closing: str,
    signature: str,
    date_label: str | None = None,
) -> bytes:
    """Render cover letter as clean single-column DOCX without complex tables."""
    resolved_date = date_label or datetime.now(timezone.utc).strftime("%B %d, %Y")
    document = docx.Document()

    for section in document.sections:
        section.top_margin = Inches(0.85)
        section.bottom_margin = Inches(0.85)
        section.left_margin = Inches(0.9)
        section.right_margin = Inches(0.9)

    name_para = document.add_paragraph()
    name_para.paragraph_format.space_after = Pt(2)
    name_run = name_para.add_run(candidate.full_name)
    name_run.bold = True
    name_run.font.size = Pt(16)
    name_run.font.name = "Calibri"
    name_run.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

    contact_parts = [
        p
        for p in (
            candidate.location,
            candidate.phone_number,
            candidate.email,
            candidate.linkedin_url,
            candidate.github_url,
            candidate.portfolio_url,
        )
        if p
    ]
    if contact_parts:
        contact_para = document.add_paragraph()
        contact_para.paragraph_format.space_after = Pt(12)
        c_run = contact_para.add_run(" | ".join(contact_parts))
        c_run.font.size = Pt(9.5)
        c_run.font.name = "Calibri"
        c_run.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    meta_para = document.add_paragraph()
    meta_para.paragraph_format.space_after = Pt(10)
    m_run = meta_para.add_run(
        f"{resolved_date}\nHiring Team — {company_name}\nRole: {job_title}"
    )
    m_run.font.size = Pt(10.5)
    m_run.font.name = "Calibri"
    m_run.font.color.rgb = RGBColor(0x33, 0x41, 0x55)

    subj_para = document.add_paragraph()
    subj_para.paragraph_format.space_after = Pt(10)
    s_run = subj_para.add_run(f"Subject: {subject_line}")
    s_run.bold = True
    s_run.font.size = Pt(10.5)
    s_run.font.name = "Calibri"

    sal_para = document.add_paragraph()
    sal_para.paragraph_format.space_after = Pt(8)
    sal_run = sal_para.add_run(salutation)
    sal_run.font.size = Pt(10.5)
    sal_run.font.name = "Calibri"

    for text in body_paragraphs:
        cleaned = text.strip()
        if not cleaned:
            continue
        p = document.add_paragraph()
        p.paragraph_format.space_after = Pt(8)
        p.paragraph_format.line_spacing = 1.15
        run = p.add_run(cleaned)
        run.font.size = Pt(10.5)
        run.font.name = "Calibri"

    closing_para = document.add_paragraph()
    closing_para.paragraph_format.space_before = Pt(8)
    closing_para.paragraph_format.space_after = Pt(4)
    cl_run = closing_para.add_run(closing)
    cl_run.font.size = Pt(10.5)
    cl_run.font.name = "Calibri"

    sig_para = document.add_paragraph()
    sig_run = sig_para.add_run(signature)
    sig_run.bold = True
    sig_run.font.size = Pt(10.5)
    sig_run.font.name = "Calibri"

    out = BytesIO()
    document.save(out)
    return out.getvalue()
