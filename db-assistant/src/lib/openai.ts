// =============================================================================
// OpenAI helper — generates a safe SQL SELECT query from a natural-language
// question and the current database schema.
// =============================================================================

import OpenAI from 'openai';

function getOpenAIClient(): OpenAI {
  const apiKey = process.env.LITELLM_API_KEY;

  if (!apiKey) {
    throw new Error('Missing LITELLM_API_KEY environment variable.');
  }

  const baseURL = process.env.LITELLM_BASE_URL;

  return new OpenAI({
    apiKey,
    ...(baseURL ? { baseURL } : {}),
  });
}

/** Shape of the JSON object that GPT-4o returns. */
interface OpenAIQueryResponse {
  sql: string;
  explanation: string;
}

/**
 * Calls OpenAI GPT-4o to convert a natural-language question into a
 * PostgreSQL SELECT query, given the database schema as context.
 *
 * @param question           - The user's natural-language question.
 * @param schemaDescription  - Plain-text description of available tables/columns.
 * @param conversationHistory - Recent turns used for follow-up question context.
 * @returns Generated SQL and a brief human-readable explanation.
 */
export async function generateSQL(
  question: string,
  schemaDescription: string,
  conversationHistory: { role: 'user' | 'assistant'; content: string }[]
): Promise<OpenAIQueryResponse> {
  const openai = getOpenAIClient();

  // ── System prompt ──────────────────────────────────────────────────────────
  const systemPrompt = `You are an expert PostgreSQL SQL assistant integrated with a Supabase database.
Your sole job is to convert natural-language questions into safe, correct PostgreSQL SELECT queries.

STRICT RULES — violating any rule is not allowed:
1. Generate ONLY SELECT statements — never DROP, DELETE, UPDATE, INSERT, ALTER, TRUNCATE, or any DDL/DML.
2. Never use SELECT INTO (it creates tables in PostgreSQL).
3. Use valid PostgreSQL syntax (not MySQL or SQL Server).
4. Add appropriate JOINs when questions span multiple tables.
5. Always LIMIT results to 100 rows unless the user explicitly asks for more.
6. Use table aliases for readability in JOINs.
7. If the question is ambiguous or unanswerable with the given schema, explain why in the "explanation" field and return sql: "".

DATABASE SCHEMA:
${schemaDescription}

Respond with ONLY valid JSON in exactly this shape — no markdown, no code fences:
{
  "sql": "SELECT ...",
  "explanation": "One-sentence description of what the query returns."
}`;

  // Build message array, capping history at 6 turns to stay within token limits
  const messages: OpenAI.Chat.ChatCompletionMessageParam[] = [
    { role: 'system', content: systemPrompt },
    ...conversationHistory.slice(-6).map((m) => ({
      role: m.role as 'user' | 'assistant',
      content: m.content,
    })),
    { role: 'user', content: question },
  ];

  const response = await openai.chat.completions.create({
    model: process.env.LITELLM_MODEL || 'gpt-4o',
    messages,
    temperature: 0,                          // deterministic SQL generation
    response_format: { type: 'json_object' }, // guaranteed JSON output
    max_tokens: 1000,
  });

  const raw = response.choices[0]?.message?.content;
  if (!raw) {
    throw new Error('OpenAI returned an empty response.');
  }

  const parsed = JSON.parse(raw) as OpenAIQueryResponse;

  if (!parsed.sql && !parsed.explanation) {
    throw new Error('OpenAI response is missing both sql and explanation fields.');
  }

  return {
    sql: parsed.sql ?? '',
    explanation: parsed.explanation ?? 'Query generated successfully.',
  };
}
