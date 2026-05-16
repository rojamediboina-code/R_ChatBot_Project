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

export interface ResearchImportantPaper {
  title: string;
  arxiv_id: string;
  url: string;
  published?: string | null;
  quality_score: number;
  relevance_note: string;
}

export interface ResearchDigestReport {
  executive_summary: string;
  key_findings: string[];
  important_papers: ResearchImportantPaper[];
  emerging_trends: string[];
  contradictions: string[];
  open_problems: string[];
  future_directions: string[];
  references: string[];
}

export interface ResearchSession {
  id: string;
  topic: string;
  model?: string | null;
  include_pdf_reading: boolean;
  max_iterations: number;
  max_papers_per_iteration: number;
  status: "pending" | "running" | "completed" | "failed";
  iterations_completed: number;
  error_message?: string | null;
  report?: ResearchDigestReport | null;
  created_at: string;
  updated_at: string;
}

export interface ResearchUpdate {
  id: string;
  session_id: string;
  step_index: number;
  event_type: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export type ResearchStreamEvent =
  | { type: "status"; stage?: string; iteration?: number; message: string }
  | {
      type: "paper";
      iteration: number;
      paper: {
        arxiv_id: string;
        title: string;
        url: string;
        published?: string | null;
        quality_score: number;
      };
    }
  | {
      type: "iteration_complete";
      iteration: number;
      new_papers: number;
      total_papers: number;
      coverage_score: number;
      enough_information: boolean;
    }
  | { type: "query_refined"; iteration: number; next_query: string }
  | { type: "decision"; decision: string; message: string; coverage_score?: number }
  | { type: "warning"; stage?: string; iteration?: number; message: string }
  | { type: "report"; report: ResearchDigestReport; paper_count: number }
  | { type: "error"; message: string };
