// =============================================================================
// Schema cache — fetches the database schema from Supabase via the
// `get_schema_info` RPC function and caches it in module scope for 5 minutes.
//
// In serverless environments (Vercel), this cache lives for the lifetime of a
// warm function instance, reducing cold-start latency for repeated questions.
// =============================================================================

import { getSupabaseAdminClient } from './supabase';
import type { DatabaseSchema, SchemaTable } from '@/types';

/** How long (ms) the schema is considered fresh before re-fetching. */
const CACHE_TTL_MS = 5 * 60 * 1000; // 5 minutes

/** Module-level singleton cache. */
let schemaCache: DatabaseSchema | null = null;

// ── Public API ────────────────────────────────────────────────────────────────

/**
 * Returns the database schema, using the module-level cache when it is still
 * within the TTL window.  Falls back to a fresh Supabase RPC call otherwise.
 */
export async function getSchema(): Promise<DatabaseSchema> {
  if (schemaCache && Date.now() - schemaCache.cachedAt.getTime() < CACHE_TTL_MS) {
    return schemaCache;
  }

  schemaCache = await fetchSchemaFromSupabase();
  return schemaCache;
}

/**
 * Formats the cached schema as a plain-text block suitable for injecting
 * into an LLM prompt.
 *
 * Example output:
 *   Table: employees
 *   Columns:
 *     id integer NOT NULL
 *     name character varying
 */
export function formatSchemaForPrompt(tables: SchemaTable[]): string {
  return tables
    .map((table) => {
      const cols = table.columns
        .map((c) => `  ${c.columnName} ${c.dataType}${c.isNullable ? '' : ' NOT NULL'}`)
        .join('\n');
      return `Table: ${table.tableName}\nColumns:\n${cols}`;
    })
    .join('\n\n');
}

/** Manually invalidate the cache (e.g. after a schema migration). */
export function invalidateSchemaCache(): void {
  schemaCache = null;
}

// ── Private helpers ───────────────────────────────────────────────────────────

interface RawSchemaRPCResult {
  tables: SchemaTable[];
}

async function fetchSchemaFromSupabase(): Promise<DatabaseSchema> {
  const supabaseAdmin = getSupabaseAdminClient();
  const { data, error } = await supabaseAdmin.rpc('get_schema_info');

  if (error) {
    throw new Error(`Schema fetch failed: ${error.message}`);
  }

  const result = data as RawSchemaRPCResult;

  return {
    tables: result?.tables ?? [],
    cachedAt: new Date(),
  };
}
