export interface ValidationDetailItem {
  loc?: Array<string | number>;
  msg?: string;
}

export interface ApiErrorPayload {
  error?: {
    code?: string;
    message?: string;
    request_id?: string;
    details?: ValidationDetailItem[] | unknown;
  };
  detail?: string;
}

function formatValidationDetails(details: unknown): string | null {
  if (!Array.isArray(details) || details.length === 0) {
    return null;
  }
  const first = details[0] as ValidationDetailItem | undefined;
  if (!first?.msg) {
    return null;
  }
  const field = Array.isArray(first.loc) ? first.loc[first.loc.length - 1] : undefined;
  const cleanedMsg = first.msg.replace(/^Value error,\s*/i, "");
  return field ? `${String(field).replaceAll("_", " ")}: ${cleanedMsg}` : cleanedMsg;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId?: string;
  readonly details?: unknown;

  constructor(
    message: string,
    options: {
      status: number;
      code?: string;
      requestId?: string;
      details?: unknown;
    }
  ) {
    super(message);
    this.name = "ApiError";
    this.status = options.status;
    this.code = options.code ?? "api_error";
    this.requestId = options.requestId;
    this.details = options.details;
  }
}

export function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_URL?.trim();
  const base = (configured || "http://localhost:8000").replace(/\/+$/, "");

  // Keep cookie host aligned when accessing localhost vs 127.0.0.1 in the browser.
  if (typeof window !== "undefined") {
    try {
      const parsed = new URL(base);
      const browserHost = window.location.hostname;
      if (
        (parsed.hostname === "localhost" || parsed.hostname === "127.0.0.1") &&
        (browserHost === "localhost" || browserHost === "127.0.0.1") &&
        parsed.hostname !== browserHost
      ) {
        parsed.hostname = browserHost;
        return parsed.toString().replace(/\/+$/, "");
      }
    } catch {
      // Ignore invalid URL and return base as-is
    }
  }

  return base;
}

interface RequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  timeoutMs?: number;
  acceptedStatuses?: number[];
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, headers, timeoutMs = 65000, acceptedStatuses = [], ...rest } = options;
  const baseUrl = getApiBaseUrl();
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = `${baseUrl}${normalizedPath}`;

  const isFormData = typeof FormData !== "undefined" && body instanceof FormData;
  const serializedBody = isFormData
    ? body
    : typeof body === "string"
      ? body
      : body !== undefined
        ? JSON.stringify(body)
        : undefined;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(url, {
      ...rest,
      credentials: "include",
      signal: controller.signal,
      headers: {
        Accept: "application/json",
        ...(!isFormData && body !== undefined ? { "Content-Type": "application/json" } : {}),
        ...headers,
      },
      body: serializedBody,
    });

    const requestId = response.headers.get("X-Request-ID") ?? undefined;
    const contentType = response.headers.get("content-type") ?? "";
    const isJson = contentType.includes("application/json");
    const payload = isJson ? ((await response.json()) as ApiErrorPayload & T) : null;

    if (!response.ok && !acceptedStatuses.includes(response.status)) {
      const validationSummary = formatValidationDetails(payload?.error?.details);
      const errorMessage =
        validationSummary ??
        payload?.error?.message ??
        payload?.detail ??
        `Request failed with status ${response.status}`;

      throw new ApiError(errorMessage, {
        status: response.status,
        code: payload?.error?.code ?? `http_${response.status}`,
        requestId: payload?.error?.request_id ?? requestId,
        details: payload?.error?.details,
      });
    }

    if (payload === null) {
      throw new ApiError("Unexpected non-JSON response from API", {
        status: response.status,
        code: "invalid_response",
        requestId,
      });
    }

    return payload as T;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("Request timed out while contacting the backend API.", {
        status: 408,
        code: "request_timeout",
      });
    }
    throw new ApiError(
      error instanceof Error
        ? `Unable to reach backend API: ${error.message}`
        : "Unable to reach backend API.",
      {
        status: 0,
        code: "network_error",
      }
    );
  } finally {
    clearTimeout(timer);
  }
}
