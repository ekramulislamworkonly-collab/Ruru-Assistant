import { apiRequest } from "@/lib/api/client";

export type NotificationType =
  | "new_relevant_job"
  | "job_matching_completed"
  | "customized_resume_generated"
  | "application_awaiting_approval"
  | "application_submitted"
  | "application_failed"
  | "interview_reminder"
  | "daily_discovery_summary";

export interface NotificationPreferencePayload {
  email_enabled: boolean;
  recipient_email: string | null;
  new_relevant_job: boolean;
  job_matching_completed: boolean;
  customized_resume_generated: boolean;
  application_awaiting_approval: boolean;
  application_submitted: boolean;
  application_failed: boolean;
  interview_reminder: boolean;
  daily_discovery_summary: boolean;
}

export interface NotificationPreferenceResponse extends NotificationPreferencePayload {
  id: string;
  user_id: string;
  smtp_configured: boolean;
  smtp_host_preview: string | null;
  effective_recipient: string;
  updated_at: string;
}

export interface NotificationLogRecord {
  id: string;
  user_id: string;
  recipient: string;
  notification_type: NotificationType | string;
  subject: string;
  body_text: string;
  body_html: string | null;
  delivery_status: string;
  error_message: string | null;
  related_job_id: string | null;
  related_application_id: string | null;
  metadata_json: Record<string, unknown>;
  sent_at: string | null;
  created_at: string;
}

export function fetchNotificationPreferences(): Promise<NotificationPreferenceResponse> {
  return apiRequest<NotificationPreferenceResponse>("/api/v1/notifications/preferences");
}

export function saveNotificationPreferences(
  payload: NotificationPreferencePayload,
): Promise<NotificationPreferenceResponse> {
  return apiRequest<NotificationPreferenceResponse>("/api/v1/notifications/preferences", {
    method: "PUT",
    body: payload,
  });
}

export function fetchNotificationHistory(params?: {
  notification_type?: string;
  delivery_status?: string;
}): Promise<NotificationLogRecord[]> {
  const qs = new URLSearchParams();
  if (params?.notification_type) qs.set("notification_type", params.notification_type);
  if (params?.delivery_status) qs.set("delivery_status", params.delivery_status);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<NotificationLogRecord[]>(`/api/v1/notifications/history${suffix}`);
}

export function sendTestNotificationApi(payload: {
  notification_type: NotificationType;
  recipient_override?: string;
}): Promise<NotificationLogRecord> {
  return apiRequest<NotificationLogRecord>("/api/v1/notifications/test", {
    method: "POST",
    body: payload,
  });
}

export function triggerDailySummaryApi(): Promise<NotificationLogRecord> {
  return apiRequest<NotificationLogRecord>("/api/v1/notifications/daily-summary", {
    method: "POST",
  });
}

export function sendInterviewReminderApi(payload: {
  application_id: string;
  interview_date: string;
  note?: string;
}): Promise<NotificationLogRecord> {
  return apiRequest<NotificationLogRecord>("/api/v1/notifications/interview-reminder", {
    method: "POST",
    body: payload,
  });
}
