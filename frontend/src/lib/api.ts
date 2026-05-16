import type {
  DatabaseQueryResult,
  ResearchSession,
  ResearchStreamEvent,
  ResearchUpdate,
} from "../types";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

type RequestOptions = RequestInit & {
  params?: Record<string, string | number | boolean | undefined>;
};

type ApiErrorPayload = {
  detail?: string | { error?: string; message?: string };
  error?: string;
  message?: string;
};

function buildUrl(path: string, params?: RequestOptions["params"]): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = new URL(`${API_BASE_URL}${normalizedPath}`);

  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined) {
        url.searchParams.append(key, String(value));
      }
    }
  }

  return url.toString();
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { params, headers, ...rest } = options;

  const response = await fetch(buildUrl(path, params), {
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...headers,
    },
    ...rest,
  });

  if (!response.ok) {
    let message = `API request failed with status ${response.status}`;

    try {
      const payload = (await response.json()) as ApiErrorPayload;
      if (typeof payload.detail === "string") {
        message = payload.detail;
      } else if (payload.detail?.message) {
        message = payload.detail.message;
      } else if (payload.detail?.error) {
        message = payload.detail.error;
      } else if (payload.error) {
        message = payload.error;
      } else if (payload.message) {
        message = payload.message;
      }
    } catch {
      // Fall back to the default message when the response body is empty or not JSON.
    }

    throw new Error(message);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export async function streamChat(
  messages: Array<{ role: "user" | "assistant"; content: string }>,
  onToken: (token: string) => void,
): Promise<void> {
  const response = await fetch(buildUrl("/api/chat"), {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ messages }),
  });

  if (!response.ok) {
    throw new Error(`Chat request failed: ${response.status}`);
  }

  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";

    for (const line of lines) {
      if (!line.startsWith("data: ")) continue;
      const data = line.slice(6);
      if (data === "[DONE]") return;
      try {
        onToken(JSON.parse(data) as string);
      } catch {
        // skip malformed lines
      }
    }
  }
}

// ── Auth ──────────────────────────────────────────────────────────────────────

import type { Thread, User } from "../types";

export async function getMe(): Promise<User> {
  return apiRequest<User>("/api/auth/me");
}

export async function loginUser(email: string, password: string): Promise<User> {
  return apiRequest<User>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export async function loginWithGoogle(credential: string): Promise<User> {
  return apiRequest<User>("/api/auth/google", {
    method: "POST",
    body: JSON.stringify({ credential }),
  });
}

export async function registerUser(email: string, password: string): Promise<User> {
  return apiRequest<User>("/api/auth/register", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export async function logoutUser(): Promise<void> {
  await apiRequest<void>("/api/auth/logout", { method: "POST" });
}

// ── Threads ───────────────────────────────────────────────────────────────────

export async function getThreads(): Promise<Thread[]> {
  return apiRequest<Thread[]>("/api/threads");
}

export async function createThread(): Promise<Thread> {
  return apiRequest<Thread>("/api/threads", {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export async function updateThread(threadId: string, title: string): Promise<Thread> {
  return apiRequest<Thread>(`/api/threads/${threadId}`, {
    method: "PATCH",
    body: JSON.stringify({ title }),
  });
}

export async function deleteThread(threadId: string): Promise<void> {
  await apiRequest<void>(`/api/threads/${threadId}`, { method: "DELETE" });
}

export async function getThreadMessages(
  threadId: string,
): Promise<Array<{ id: string; role: string; content: string }>> {
  return apiRequest(`/api/threads/${threadId}/messages`);
}

// ── Streaming chat (thread-scoped) ────────────────────────────────────────────

export async function streamChatInThread(
  threadId: string,
  content: string,
  onToken: (token: string) => void,
  attachments?: Array<{ kind: string; url?: string; name?: string; mime_type?: string }>,
  model?: string,
): Promise<void> {
  const response = await fetch(buildUrl(`/api/chat/${threadId}`), {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      content,
      model: model ?? null,
      attachments: attachments ?? [],
    }),
  });

  if (!response.ok) {
    throw new Error(`Chat request failed: ${response.status}`);
  }

  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";

    for (const line of lines) {
      if (!line.startsWith("data: ")) continue;
      const data = line.slice(6);
      if (data === "[DONE]") return;
      try {
        onToken(JSON.parse(data) as string);
      } catch {
        // skip malformed lines
      }
    }
  }
}

export async function generateImageInThread(
  threadId: string,
  input: {
    prompt: string;
    style?: string;
    size?: "1024x1024" | "1536x1024" | "1024x1536";
  },
  model?: string,
): Promise<{ image_url: string; prompt: string; model: string; assistant_content: string }> {
  return apiRequest(`/api/chat/${threadId}/image`, {
    method: "POST",
    body: JSON.stringify({
      prompt: input.prompt,
      style: input.style ?? null,
      size: input.size ?? null,
      model: model ?? null,
    }),
  });
}

export async function queryDatabase(
  question: string,
  model?: string,
): Promise<{ sql: string; explanation: string; results?: DatabaseQueryResult; error?: string }> {
  const data = await apiRequest<{
    sql: string;
    explanation: string;
    error?: string;
    results?: {
      columns: string[];
      rows: Record<string, unknown>[];
      row_count: number;
      execution_time_ms: number;
    };
  }>("/api/db/query", {
    method: "POST",
    body: JSON.stringify({ question, model: model ?? null }),
  });

  return {
    sql: data.sql,
    explanation: data.explanation,
    error: data.error,
    results: data.results
      ? {
          columns: data.results.columns,
          rows: data.results.rows,
          rowCount: data.results.row_count,
          executionTimeMs: data.results.execution_time_ms,
        }
      : undefined,
  };
}

// -- File upload ---------------------------------------------------------------

export async function getModels(): Promise<string[]> {
  const data = await apiRequest<{ models: string[] }>("/api/models");
  return data.models;
}

export async function uploadFile(
  file: File,
  threadId?: string,
): Promise<{ url: string; indexed?: boolean; file_id?: string }> {
  const formData = new FormData();
  formData.append('file', file);
  if (threadId) {
    formData.append('thread_id', threadId);
  }
  const response = await fetch(buildUrl('/api/upload'), {
    method: 'POST',
    credentials: 'include',
    body: formData,
  });
  if (!response.ok) {
    let message = `Upload failed: ${response.status}`;
    try {
      const payload = (await response.json()) as ApiErrorPayload;
      if (typeof payload.detail === 'string') message = payload.detail;
      else if (payload.detail?.message) message = payload.detail.message;
    } catch { /* ignore */ }
    throw new Error(message);
  }
  return (await response.json()) as { url: string; indexed?: boolean; file_id?: string };
}

export async function getRagFiles(
  threadId: string,
): Promise<Array<{ file_id: string; filename: string }>> {
  const data = await apiRequest<{ files: Array<{ file_id: string; filename: string }> }>(
    `/api/chat/${threadId}/rag`,
  );
  return data.files;
}

export async function reindexThreadRag(
  threadId: string,
): Promise<{
  indexed_files: number;
  indexed_chunks: number;
  skipped_files: number;
  files: Array<{ file_id: string; filename: string }>;
}> {
  return apiRequest(`/api/chat/${threadId}/rag/reindex`, {
    method: "POST",
  });
}

// ── Dataframe Query ────────────────────────────────────────────────────────────

export interface DataframeQueryResponse {
  answer: string;
  source_type: "file" | "google_sheet";
  source_name: string;
  row_count: number;
  column_count: number;
  columns: string[];
  error?: string | null;
}

export async function queryDataframe(payload: {
  question: string;
  model?: string;
  file?: File;
  google_sheet_id?: string;
  google_sheet_url?: string;
  worksheet?: string;
}): Promise<DataframeQueryResponse> {
  const form = new FormData();
  form.append("question", payload.question);
  if (payload.model) form.append("model", payload.model);
  if (payload.file) form.append("file", payload.file);
  if (payload.google_sheet_id) form.append("google_sheet_id", payload.google_sheet_id);
  if (payload.google_sheet_url) form.append("google_sheet_url", payload.google_sheet_url);
  if (payload.worksheet) form.append("worksheet", payload.worksheet);

  const response = await fetch(buildUrl("/api/dataframe/query"), {
    method: "POST",
    credentials: "include",
    body: form,
  });

  if (!response.ok) {
    let message = `Dataframe query failed: ${response.status}`;
    try {
      const payload = (await response.json()) as ApiErrorPayload;
      if (typeof payload.detail === "string") message = payload.detail;
      else if (payload.detail?.message) message = payload.detail.message;
    } catch { /* ignore */ }
    throw new Error(message);
  }

  return (await response.json()) as DataframeQueryResponse;
}

export async function getThreadImages(
  threadId: string,
): Promise<
  Array<{
    id: string;
    thread_id: string | null;
    message_id: string | null;
    source: "uploaded" | "generated";
    storage_url: string;
    mime_type: string;
    original_filename: string | null;
    prompt: string | null;
    created_at: string;
  }>
> {
  const data = await apiRequest<{
    images: Array<{
      id: string;
      thread_id: string | null;
      message_id: string | null;
      source: "uploaded" | "generated";
      storage_url: string;
      mime_type: string;
      original_filename: string | null;
      prompt: string | null;
      created_at: string;
    }>;
  }>(`/api/chat/${threadId}/images`);
  return data.images;
}

export async function createResearchSession(payload: {
  topic: string;
  include_pdf_reading?: boolean;
  max_iterations?: number;
  max_papers_per_iteration?: number;
  model?: string;
}): Promise<ResearchSession> {
  return apiRequest<ResearchSession>("/api/research/sessions", {
    method: "POST",
    body: JSON.stringify({
      topic: payload.topic,
      include_pdf_reading: payload.include_pdf_reading ?? false,
      max_iterations: payload.max_iterations ?? 3,
      max_papers_per_iteration: payload.max_papers_per_iteration ?? 8,
      model: payload.model ?? null,
    }),
  });
}

export async function getResearchSessions(): Promise<ResearchSession[]> {
  return apiRequest<ResearchSession[]>("/api/research/sessions");
}

export async function getResearchSession(sessionId: string): Promise<ResearchSession> {
  return apiRequest<ResearchSession>(`/api/research/sessions/${sessionId}`);
}

export async function getResearchUpdates(sessionId: string): Promise<ResearchUpdate[]> {
  return apiRequest<ResearchUpdate[]>(`/api/research/sessions/${sessionId}/updates`);
}

export async function deleteResearchSession(sessionId: string): Promise<void> {
  await apiRequest<void>(`/api/research/sessions/${sessionId}`, {
    method: "DELETE",
  });
}

export async function runResearchSession(
  sessionId: string,
  onEvent: (event: ResearchStreamEvent) => void,
): Promise<void> {
  const response = await fetch(buildUrl(`/api/research/sessions/${sessionId}/run`), {
    method: "POST",
    credentials: "include",
  });

  if (!response.ok) {
    let message = `Research run failed: ${response.status}`;
    try {
      const payload = (await response.json()) as ApiErrorPayload;
      if (typeof payload.detail === "string") message = payload.detail;
      else if (payload.detail?.message) message = payload.detail.message;
    } catch {
      // ignore
    }
    throw new Error(message);
  }

  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";

    for (const line of lines) {
      if (!line.startsWith("data: ")) continue;
      const data = line.slice(6).trim();
      if (data === "[DONE]") return;
      try {
        onEvent(JSON.parse(data) as ResearchStreamEvent);
      } catch {
        // skip malformed lines
      }
    }
  }
}
