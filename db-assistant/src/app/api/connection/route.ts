// =============================================================================
// GET /api/connection
//
// Quick health endpoint used by the UI to verify whether Supabase + schema
// RPCs are reachable before the user sends natural-language questions.
// =============================================================================

import { NextResponse } from 'next/server';
import { getSchema } from '@/lib/schema-cache';

export async function GET() {
  try {
    const schema = await getSchema();

    return NextResponse.json({
      connected: true,
      tableCount: schema.tables.length,
      checkedAt: new Date().toISOString(),
    });
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : 'Database connectivity check failed.';
    console.error('[/api/connection]', message);

    return NextResponse.json(
      {
        connected: false,
        error: message,
        checkedAt: new Date().toISOString(),
      },
      { status: 503 }
    );
  }
}