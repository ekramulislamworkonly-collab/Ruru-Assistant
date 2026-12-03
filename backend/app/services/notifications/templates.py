from dataclasses import dataclass
from datetime import datetime, timezone
import html

from app.schemas.notification import NotificationType

NOTIFICATION_TITLES: dict[NotificationType, str] = {
    "new_relevant_job": "New Relevant Job Discovered",
    "job_matching_completed": "AI Job Matching Completed",
    "customized_resume_generated": "Customized Resume Generated",
    "application_awaiting_approval": "Application Awaiting Your Approval",
    "application_submitted": "Application Successfully Submitted",
    "application_failed": "Application Submission Failed",
    "interview_reminder": "Interview Reminder",
    "daily_discovery_summary": "Daily Job Discovery Summary",
}


@dataclass
class RenderedEmailContent:
    subject: str
    body_text: str
    body_html: str
    metadata_json: dict


def render_job_notification_email(
    *,
    notification_type: NotificationType,
    candidate_name: str,
    company_name: str,
    job_title: str,
    match_score: int | None,
    location: str | None,
    application_url: str,
    application_status: str,
    relevant_dates: dict[str, str],
    extra_note: str | None = None,
) -> RenderedEmailContent:
    """Render structured HTML and plain-text email containing all required job/application fields."""
    type_title = NOTIFICATION_TITLES.get(notification_type, notification_type)
    score_display = f"{match_score}%" if match_score is not None else "Not scored yet"
    location_display = (location or "").strip() or "Not specified"
    date_lines = [f"- {label}: {value}" for label, value in relevant_dates.items() if value]
    if not date_lines:
        date_lines = [f"- Notification Timestamp: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}"]

    subject = f"[Ruru AI] {type_title}: {job_title} at {company_name}"

    text_parts = [
        f"Hello {candidate_name},",
        "",
        f"{type_title}",
        "",
        f"Company Name: {company_name}",
        f"Job Title: {job_title}",
        f"Match Score: {score_display}",
        f"Location: {location_display}",
        f"Application Status: {application_status}",
        f"Application URL: {application_url}",
        "",
        "Relevant Dates:",
        *date_lines,
    ]
    if extra_note:
        text_parts.extend(["", f"Details: {extra_note}"])
    text_parts.extend(["", "— Ruru Assistant"])
    body_text = "\n".join(text_parts)

    dates_html = "".join(
        f"<li><strong>{html.escape(k)}:</strong> {html.escape(v)}</li>"
        for k, v in relevant_dates.items()
        if v
    ) or f"<li><strong>Timestamp:</strong> {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}</li>"

    note_html = (
        f"<p style='margin-top:12px;padding:10px;background:#f8fafc;border-left:3px solid #2563eb;'>{html.escape(extra_note)}</p>"
        if extra_note
        else ""
    )

    body_html = f"""<!DOCTYPE html>
<html>
<body style="font-family:Arial,sans-serif;color:#0f172a;line-height:1.5;max-width:640px;margin:0 auto;padding:16px;">
  <h2 style="margin:0 0 8px;color:#1e293b;">{html.escape(type_title)}</h2>
  <p style="margin:0 0 16px;color:#475569;">Hello {html.escape(candidate_name)},</p>
  <table style="width:100%;border-collapse:collapse;border:1px solid #cbd5e1;font-size:14px;">
    <tr><td style="padding:8px;border:1px solid #e2e8f0;font-weight:bold;">Company Name</td><td style="padding:8px;border:1px solid #e2e8f0;">{html.escape(company_name)}</td></tr>
    <tr><td style="padding:8px;border:1px solid #e2e8f0;font-weight:bold;">Job Title</td><td style="padding:8px;border:1px solid #e2e8f0;">{html.escape(job_title)}</td></tr>
    <tr><td style="padding:8px;border:1px solid #e2e8f0;font-weight:bold;">Match Score</td><td style="padding:8px;border:1px solid #e2e8f0;">{html.escape(score_display)}</td></tr>
    <tr><td style="padding:8px;border:1px solid #e2e8f0;font-weight:bold;">Location</td><td style="padding:8px;border:1px solid #e2e8f0;">{html.escape(location_display)}</td></tr>
    <tr><td style="padding:8px;border:1px solid #e2e8f0;font-weight:bold;">Application Status</td><td style="padding:8px;border:1px solid #e2e8f0;">{html.escape(application_status)}</td></tr>
    <tr><td style="padding:8px;border:1px solid #e2e8f0;font-weight:bold;">Application URL</td><td style="padding:8px;border:1px solid #e2e8f0;"><a href="{html.escape(application_url)}">{html.escape(application_url)}</a></td></tr>
  </table>
  <h4 style="margin:16px 0 6px;">Relevant Dates</h4>
  <ul style="margin:0;padding-left:18px;font-size:13px;">{dates_html}</ul>
  {note_html}
  <p style="margin-top:20px;font-size:12px;color:#64748b;">Sent by Ruru Assistant (100% Free SMTP Engine)</p>
</body>
</html>"""

    return RenderedEmailContent(
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        metadata_json={
            "company_name": company_name,
            "job_title": job_title,
            "match_score": match_score,
            "location": location_display,
            "application_url": application_url,
            "application_status": application_status,
            "relevant_dates": relevant_dates,
        },
    )


def render_daily_summary_email(
    *,
    candidate_name: str,
    summary_date: str,
    jobs_summary: list[dict],
    total_discovered_today: int,
    total_applications: int,
    awaiting_approval_count: int,
) -> RenderedEmailContent:
    """Render the Daily Job Discovery Summary email with per-job details."""
    subject = f"[Ruru AI] Daily Job Discovery Summary ({summary_date}) — {total_discovered_today} Jobs"

    lines = [
        f"Hello {candidate_name},",
        "",
        f"Daily Job Discovery Summary for {summary_date}",
        f"- Jobs Discovered (24h): {total_discovered_today}",
        f"- Total Tracked Applications: {total_applications}",
        f"- Awaiting Approval: {awaiting_approval_count}",
        "",
    ]
    rows_html: list[str] = []

    if jobs_summary:
        lines.append("Highlighted Discovered Roles:")
        for item in jobs_summary:
            score_str = f"{item['match_score']}%" if item.get("match_score") is not None else "N/A"
            loc_str = item.get("location") or "Not specified"
            status_str = item.get("application_status") or "Discovered"
            url_str = item.get("application_url") or ""
            date_str = item.get("discovered_date") or summary_date

            lines.append(
                f"• {item['job_title']} at {item['company_name']} | Match: {score_str} | "
                f"Location: {loc_str} | Status: {status_str} | Date: {date_str} | {url_str}"
            )
            rows_html.append(
                f"<tr>"
                f"<td style='padding:6px;border:1px solid #e2e8f0;'>{html.escape(str(item['company_name']))}</td>"
                f"<td style='padding:6px;border:1px solid #e2e8f0;'>{html.escape(str(item['job_title']))}</td>"
                f"<td style='padding:6px;border:1px solid #e2e8f0;'>{html.escape(score_str)}</td>"
                f"<td style='padding:6px;border:1px solid #e2e8f0;'>{html.escape(str(loc_str))}</td>"
                f"<td style='padding:6px;border:1px solid #e2e8f0;'>{html.escape(str(status_str))}</td>"
                f"<td style='padding:6px;border:1px solid #e2e8f0;'>{html.escape(str(date_str))}</td>"
                f"<td style='padding:6px;border:1px solid #e2e8f0;'><a href='{html.escape(str(url_str))}'>Link</a></td>"
                f"</tr>"
            )
    else:
        lines.append("No new jobs discovered in the last 24 hours.")

    lines.extend(["", "— Ruru Assistant"])
    body_text = "\n".join(lines)

    table_block = (
        f"""<table style="width:100%;border-collapse:collapse;font-size:13px;margin-top:12px;">
        <tr style="background:#f1f5f9;">
          <th style="padding:6px;border:1px solid #cbd5e1;text-align:left;">Company</th>
          <th style="padding:6px;border:1px solid #cbd5e1;text-align:left;">Job Title</th>
          <th style="padding:6px;border:1px solid #cbd5e1;text-align:left;">Match</th>
          <th style="padding:6px;border:1px solid #cbd5e1;text-align:left;">Location</th>
          <th style="padding:6px;border:1px solid #cbd5e1;text-align:left;">Status</th>
          <th style="padding:6px;border:1px solid #cbd5e1;text-align:left;">Date</th>
          <th style="padding:6px;border:1px solid #cbd5e1;text-align:left;">URL</th>
        </tr>
        {"".join(rows_html)}
      </table>"""
        if rows_html
        else "<p>No new jobs discovered in the last 24 hours.</p>"
    )

    body_html = f"""<!DOCTYPE html>
<html>
<body style="font-family:Arial,sans-serif;color:#0f172a;line-height:1.5;max-width:740px;margin:0 auto;padding:16px;">
  <h2 style="margin:0 0 8px;">Daily Job Discovery Summary ({html.escape(summary_date)})</h2>
  <p>Hello {html.escape(candidate_name)},</p>
  <ul>
    <li><strong>Jobs Discovered (24h):</strong> {total_discovered_today}</li>
    <li><strong>Total Tracked Applications:</strong> {total_applications}</li>
    <li><strong>Awaiting Approval:</strong> {awaiting_approval_count}</li>
  </ul>
  {table_block}
  <p style="margin-top:20px;font-size:12px;color:#64748b;">Sent by Ruru Assistant Daily Digest</p>
</body>
</html>"""

    return RenderedEmailContent(
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        metadata_json={
            "summary_date": summary_date,
            "total_discovered_today": total_discovered_today,
            "total_applications": total_applications,
            "awaiting_approval_count": awaiting_approval_count,
            "jobs_count": len(jobs_summary),
        },
    )
