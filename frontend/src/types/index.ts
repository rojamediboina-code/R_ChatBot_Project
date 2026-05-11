export type Role = "user" | "assistant";

export type AttachmentKind = "image" | "video" | "document" | "table" | "formula" | "code";

export interface Attachment {
  id: string;
  kind: AttachmentKind;
  /** local File object before upload */
  file?: File;
  /** object URL (preview) or server URL (after upload) */
  url?: string;
  /** original file name */
  name?: string;
  /** MIME type for uploaded files */
  mimeType?: string;
  /** text content for table / formula / code */
  content?: string;
  /** language for code blocks */
  language?: string;
}

export interface ChatMessage {
  id: string;
  role: Role;
  content: string;
  attachments?: Attachment[];
  databaseQuery?: DatabaseQueryPayload;
}

export interface DatabaseQueryResult {
  columns: string[];
  rows: Record<string, unknown>[];
  rowCount: number;
  executionTimeMs: number;
}

export interface DatabaseQueryPayload {
  sql: string;
  results?: DatabaseQueryResult;
}

export interface User {
  id: string;
  email: string;
}

export interface Thread {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ThreadImageAsset {
  id: string;
  thread_id: string | null;
  message_id: string | null;
  source: "uploaded" | "generated";
  storage_url: string;
  mime_type: string;
  original_filename: string | null;
  prompt: string | null;
  created_at: string;
}
