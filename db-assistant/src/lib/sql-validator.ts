// =============================================================================
// SQL Validator — ensures only safe SELECT queries reach the database.
// All validation happens server-side before any Supabase RPC call.
// =============================================================================

/**
 * Keywords that must never appear in an allowed query.
 * This list covers DDL, DML, and common injection patterns.
 */
const FORBIDDEN_KEYWORDS: string[] = [
  'DROP',
  'DELETE',
  'UPDATE',
  'INSERT',
  'ALTER',
  'CREATE',
  'TRUNCATE',
  'EXEC',
  'EXECUTE',
  'GRANT',
  'REVOKE',
  'COPY',
  'INTO',     // blocks SELECT INTO (creates tables in PostgreSQL)
  'MERGE',
  'REPLACE',
  'XP_',      // SQL Server extended procedures (extra safety)
];

/** Result of a SQL validation check. */
export interface ValidationResult {
  valid: boolean;
  error?: string;
}

/**
 * Validates that the provided SQL string is a safe, single SELECT statement.
 *
 * Rules enforced:
 *  1. Must begin with SELECT (after trimming whitespace).
 *  2. Must not contain any forbidden keyword as a whole word.
 *  3. Must not contain multiple statements (semicolons between non-empty parts).
 *  4. Must not contain inline comment markers that could hide injected code.
 */
export function validateSQL(sql: string): ValidationResult {
  const trimmed = sql.trim();

  // ── Rule 1: must be a SELECT statement ──────────────────────────────────────
  if (!trimmed.toUpperCase().startsWith('SELECT')) {
    return { valid: false, error: 'Only SELECT queries are allowed.' };
  }

  // ── Rule 2: no forbidden keywords ───────────────────────────────────────────
  for (const keyword of FORBIDDEN_KEYWORDS) {
    // \b provides whole-word matching; 'i' flag = case-insensitive
    const regex = new RegExp(`\\b${keyword}\\b`, 'i');
    if (regex.test(trimmed)) {
      return {
        valid: false,
        error: `Query contains forbidden keyword: ${keyword}`,
      };
    }
  }

  // ── Rule 3: no inline comment markers (-- or /*) ────────────────────────────
  // Strip string literals first so comments inside strings don't trigger this.
  const withoutStrings = trimmed.replace(/'(?:[^']|'')*'/g, "''");
  if (withoutStrings.includes('--') || withoutStrings.includes('/*')) {
    return { valid: false, error: 'SQL comments are not allowed in queries.' };
  }

  // ── Rule 4: single statement only ───────────────────────────────────────────
  const parts = withoutStrings.split(';').filter((s) => s.trim().length > 0);
  if (parts.length > 1) {
    return { valid: false, error: 'Multiple SQL statements are not allowed.' };
  }

  return { valid: true };
}
