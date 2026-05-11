// =============================================================================
// Shared TypeScript types for the AI Database Assistant
// =============================================================================

/** A single chat message (user question or AI response). */
export interface Message {
  id: string;
  role: 'user' | 'assistant';
  /** The natural-language content displayed in the chat bubble. */
  content: string;
  /** The generated SQL query (present on assistant messages). */
  sql?: string;
  /** Query results returned from Supabase. */
  results?: QueryResult;
  /** Error message if something went wrong. */
  error?: string;
  timestamp: Date;
}

/** Structured result set returned after executing a SQL query. */
export interface QueryResult {
  /** Ordered list of column names. */
  columns: string[];
  /** Array of row objects — keys are column names. */
  rows: Record<string, unknown>[];
  /** Total number of rows returned. */
  rowCount: number;
  /** Server-side execution time in milliseconds. */
  executionTime: number;
}

/** A single column descriptor from the database schema. */
export interface SchemaColumn {
  columnName: string;
  dataType: string;
  isNullable: boolean;
}

/** A single table descriptor from the database schema. */
export interface SchemaTable {
  tableName: string;
  columns: SchemaColumn[];
}

/** Cached snapshot of the full database schema. */
export interface DatabaseSchema {
  tables: SchemaTable[];
  /** When this cache entry was populated. */
  cachedAt: Date;
}

/** An entry in the persistent query history sidebar. */
export interface QueryHistoryItem {
  id: string;
  question: string;
  sql: string;
  timestamp: Date;
  rowCount: number;
}

// --------------- API contract ------------------------------------------------

/** Request body for POST /api/query */
export interface ApiQueryRequest {
  question: string;
  /** Recent conversation turns sent for context (max last 10). */
  conversationHistory: { role: 'user' | 'assistant'; content: string }[];
}

/** Response body from POST /api/query */
export interface ApiQueryResponse {
  /** The generated SQL statement. */
  sql: string;
  /** AI explanation of what the query does. */
  explanation: string;
  /** Present when the query executed successfully. */
  results?: QueryResult;
  /** Present when something went wrong. */
  error?: string;
}

/** Response body from GET /api/connection */
export interface ApiConnectionResponse {
  connected: boolean;
  tableCount?: number;
  checkedAt: string;
  error?: string;
}
