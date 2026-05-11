// =============================================================================
// POST /api/query
//
// Accepts a natural-language question, converts it to SQL via OpenAI,
// validates the SQL for safety, executes it against Supabase, and returns
// the results as structured JSON.
//
// Security layers applied (in order):
//   1. Input validation — question must be a non-empty string.
//   2. SQL validation  — only single SELECT statements are permitted.
//   3. Query timeout   — hard 10-second cap prevents long-running queries.
//   4. Supabase RPC    — the DB function also enforces SELECT-only as a guard.
// =============================================================================

import { NextRequest, NextResponse } from 'next/server';
import { generateSQL } from '@/lib/openai';
import { validateSQL } from '@/lib/sql-validator';
import { getSchema, formatSchemaForPrompt } from '@/lib/schema-cache';
import { getSupabaseAdminClient } from '@/lib/supabase';
import type { ApiQueryRequest, ApiQueryResponse, QueryResult } from '@/types';

/** Maximum time (ms) we allow a database query to run. */
const QUERY_TIMEOUT_MS = 10_000;

export async function POST(request: NextRequest) {
  try {
    // ── 1. Parse and validate the request body ────────────────────────────────
    const body = (await request.json()) as ApiQueryRequest;
    const { question, conversationHistory = [] } = body;

    if (!question || typeof question !== 'string' || !question.trim()) {
      return NextResponse.json(
        { error: 'A non-empty question string is required.' },
        { status: 400 }
      );
    }

    // ── 2. Load the database schema (cached) ──────────────────────────────────
    const schema = await getSchema();

    if (schema.tables.length === 0) {
      return NextResponse.json(
        {
          error:
            'No tables found in the database schema. ' +
            'Make sure you have run supabase/setup.sql and that get_schema_info() is accessible.',
        },
        { status: 500 }
      );
    }

    const schemaDescription = formatSchemaForPrompt(schema.tables);

    // ── 3. Generate SQL with OpenAI ───────────────────────────────────────────
    const { sql, explanation } = await generateSQL(
      question.trim(),
      schemaDescription,
      conversationHistory
    );

    // If the AI could not produce SQL (e.g. question out of scope), report back.
    if (!sql) {
      return NextResponse.json(
        { sql: '', explanation, error: explanation } as ApiQueryResponse,
        { status: 400 }
      );
    }

    // ── 4. Validate the generated SQL for safety ──────────────────────────────
    const validation = validateSQL(sql);
    if (!validation.valid) {
      return NextResponse.json(
        {
          sql,
          explanation,
          error: `Security validation failed: ${validation.error}`,
        } as ApiQueryResponse,
        { status: 400 }
      );
    }

    // ── 5. Execute the query with a timeout guard ─────────────────────────────
    const startTime = Date.now();

    const supabaseAdmin = getSupabaseAdminClient();

    const queryPromise = supabaseAdmin.rpc('execute_safe_query', {
      query_text: sql,
    });

    const timeoutPromise = new Promise<never>((_, reject) =>
      setTimeout(
        () => reject(new Error(`Query timed out after ${QUERY_TIMEOUT_MS / 1000}s`)),
        QUERY_TIMEOUT_MS
      )
    );

    const { data, error: dbError } = await Promise.race([queryPromise, timeoutPromise]);

    const executionTime = Date.now() - startTime;

    if (dbError) {
      return NextResponse.json(
        {
          sql,
          explanation,
          error: `Query execution failed: ${dbError.message}`,
        } as ApiQueryResponse,
        { status: 400 }
      );
    }

    // ── 6. Shape the response ─────────────────────────────────────────────────
    // The RPC function returns a JSONB array; Supabase JS client parses it.
    const rows = Array.isArray(data) ? (data as Record<string, unknown>[]) : [];
    const columns = rows.length > 0 ? Object.keys(rows[0]) : [];

    const results: QueryResult = {
      columns,
      rows,
      rowCount: rows.length,
      executionTime,
    };

    return NextResponse.json({ sql, explanation, results } as ApiQueryResponse);
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : 'Unexpected server error.';
    console.error('[/api/query]', message);
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
