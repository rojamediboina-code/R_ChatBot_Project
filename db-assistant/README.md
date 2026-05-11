# AI Database Assistant

An AI-powered natural language interface for your Supabase PostgreSQL database.  
Ask questions in plain English — the app generates safe SQL, runs it, and returns results in a clean table.

---

## Features

| Feature | Details |
|---|---|
| Natural language → SQL | GPT-4o converts your question into a PostgreSQL SELECT query |
| Schema auto-detection | Schema is read from Supabase via `information_schema` + cached for 5 min |
| SELECT-only security | Multi-layer validation prevents any write/DDL operations |
| Chat UI | Conversation history gives GPT-4o context for follow-up questions |
| Query history sidebar | Quickly re-run past successful queries |
| Example prompts | Clickable examples on the empty state |
| Dark mode | Full dark-mode UI using Tailwind CSS |
| Error handling | Clear error messages for invalid questions or DB failures |
| Vercel-ready | Zero-config deployment via `vercel deploy` |

---

## Tech Stack

- **Next.js 14** — App Router, API Routes
- **TypeScript** — full type safety throughout
- **Tailwind CSS** — utility-first dark-mode UI
- **Supabase** (`@supabase/supabase-js`) — PostgreSQL + RLS
- **LiteLLM** (OpenAI-compatible API) — natural language → SQL generation

---

## Project Structure

```
db-assistant/
├── supabase/
│   └── setup.sql              # Run this in Supabase SQL Editor first
├── src/
│   ├── app/
│   │   ├── layout.tsx         # Root layout with dark-mode class
│   │   ├── page.tsx           # Home page
│   │   ├── globals.css        # Tailwind directives + global styles
│   │   └── api/
│   │       ├── query/route.ts # POST — NL → SQL → execute → results
│   │       └── schema/route.ts# GET  — cached schema endpoint
│   ├── components/
│   │   ├── ChatInterface.tsx  # Main orchestration component
│   │   ├── MessageBubble.tsx  # Individual chat message
│   │   ├── QueryResults.tsx   # Scrollable results table
│   │   ├── QueryHistorySidebar.tsx
│   │   ├── ExamplePrompts.tsx
│   │   └── LoadingSpinner.tsx
│   ├── lib/
│   │   ├── supabase.ts        # Supabase clients (public + admin)
│   │   ├── openai.ts          # OpenAI GPT-4o wrapper
│   │   ├── sql-validator.ts   # SELECT-only safety checks
│   │   └── schema-cache.ts    # 5-minute in-memory schema cache
│   └── types/
│       └── index.ts           # Shared TypeScript interfaces
├── .env.local.example         # Copy → .env.local and fill in keys
├── next.config.js
├── tailwind.config.js
├── tsconfig.json
└── package.json
```

---

## Quick Start

### 1 — Install dependencies

```bash
cd db-assistant
npm install
```

### 2 — Configure environment variables

```bash
cp .env.local.example .env.local
```

Open `.env.local` and fill in your credentials:

```env
NEXT_PUBLIC_SUPABASE_URL=https://your-project-id.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=your_anon_key
SUPABASE_SERVICE_ROLE_KEY=your_service_role_key
LITELLM_API_KEY=sk-your_litellm_key
LITELLM_BASE_URL=http://localhost:4000/v1
LITELLM_MODEL=gpt-4o
```

**Where to find these values:**

| Variable | Location |
|---|---|
| `NEXT_PUBLIC_SUPABASE_URL` | Supabase Dashboard → Project Settings → API |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Supabase Dashboard → Project Settings → API |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase Dashboard → Project Settings → API (⚠ keep secret) |
| `LITELLM_API_KEY` | Your LiteLLM proxy key |
| `LITELLM_BASE_URL` (optional) | LiteLLM endpoint (for example `http://localhost:4000/v1`) |
| `LITELLM_MODEL` (optional) | Model routed by LiteLLM (for example `openai/gpt-4o-mini`) |

### 3 — Set up the Supabase database

1. Open your Supabase project dashboard.
2. Go to **SQL Editor** → **New Query**.
3. Paste the entire contents of `supabase/setup.sql`.
4. Click **Run**.

This creates:
- `departments` and `employees` sample tables with data
- Row Level Security policies
- `get_schema_info()` — schema introspection RPC
- `execute_safe_query(text)` — safe SQL executor RPC

### 4 — Start the development server

```bash
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).

---

## Security Model

### Client → Server
- Questions are sent as plain text to the Next.js API route.
- The `SUPABASE_SERVICE_ROLE_KEY` and `LITELLM_API_KEY` are **never** exposed to the browser.

### SQL validation (multi-layer)
| Layer | Where | What it checks |
|---|---|---|
| 1 | `src/lib/sql-validator.ts` | Must start with `SELECT`; no forbidden keywords; no comments; single statement |
| 2 | `supabase/setup.sql` (DB function) | Secondary regex check inside PostgreSQL as defence-in-depth |

### Forbidden SQL operations
`DROP` · `DELETE` · `UPDATE` · `INSERT` · `ALTER` · `CREATE` · `TRUNCATE` · `EXECUTE` · `GRANT` · `REVOKE` · `COPY` · `INTO` · `MERGE`

### Row Level Security
All tables have RLS enabled with read-only policies.

---

## Example Questions

```
"Show all employees earning above 50000"
"Which department has the highest average salary?"
"List employees hired after January 2023"
"How many employees are in each department?"
"Show all departments and their locations"
"Who are the top 5 highest paid employees?"
"What is the average salary in Engineering?"
"Show me employees in Sales and Finance sorted by salary"
```

---

## Deployment (Vercel)

```bash
npm install -g vercel
vercel deploy
```

Set the same four environment variables in your Vercel project:  
**Project Settings → Environment Variables**

---

## Extending to Your Own Database

The app automatically reads your schema via `get_schema_info()` — no hard-coded table names.

To add RLS policies for your own tables, run in Supabase SQL Editor:

```sql
ALTER TABLE your_table ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Allow read" ON your_table FOR SELECT USING (true);
```

---

## Development

```bash
npm run dev     # Start dev server (http://localhost:3000)
npm run build   # Production build
npm run lint    # ESLint
```
