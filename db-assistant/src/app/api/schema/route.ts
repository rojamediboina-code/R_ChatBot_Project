// =============================================================================
// GET /api/schema
//
// Returns the cached database schema (tables + columns) as JSON.
// Useful for the front-end to display schema info or for debugging.
// =============================================================================

import { NextResponse } from 'next/server';
import { getSchema } from '@/lib/schema-cache';

export async function GET() {
  try {
    const schema = await getSchema();
    return NextResponse.json(schema);
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : 'Failed to fetch schema.';
    console.error('[/api/schema]', message);
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
