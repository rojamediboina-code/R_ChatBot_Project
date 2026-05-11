-- =============================================================================
-- AI Database Assistant — Supabase Setup Script
--
-- Run this entire file in the Supabase SQL Editor:
--   Dashboard → SQL Editor → New Query → Paste → Run
--
-- What this script does:
--   1. Creates sample tables:  departments, employees
--   2. Inserts sample data
--   3. Enables Row Level Security (RLS)
--   4. Creates RLS policies (allow read for everyone)
--   5. Creates the get_schema_info() RPC function
--   6. Creates the execute_safe_query() RPC function
--   7. Grants necessary permissions
-- =============================================================================


-- ── 1. Sample tables ──────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS departments (
  id         SERIAL PRIMARY KEY,
  name       VARCHAR(100) NOT NULL,
  location   VARCHAR(100) NOT NULL,
  created_at TIMESTAMPTZ  DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS employees (
  id            SERIAL PRIMARY KEY,
  name          VARCHAR(100)    NOT NULL,
  department_id INTEGER         REFERENCES departments(id),
  department    VARCHAR(100),
  salary        DECIMAL(10, 2)  NOT NULL,
  hire_date     DATE            NOT NULL,
  email         VARCHAR(150)    UNIQUE,
  created_at    TIMESTAMPTZ     DEFAULT NOW()
);


-- ── 2. Sample data ────────────────────────────────────────────────────────────

INSERT INTO departments (name, location) VALUES
  ('Engineering', 'San Francisco'),
  ('Marketing',   'New York'),
  ('Sales',       'Chicago'),
  ('HR',          'Austin'),
  ('Finance',     'Boston')
ON CONFLICT DO NOTHING;

INSERT INTO employees (name, department_id, department, salary, hire_date, email) VALUES
  ('Alice Johnson',  1, 'Engineering', 95000.00,  '2021-03-15', 'alice@example.com'),
  ('Bob Smith',      1, 'Engineering', 88000.00,  '2022-07-01', 'bob@example.com'),
  ('Carol White',    2, 'Marketing',   72000.00,  '2020-11-20', 'carol@example.com'),
  ('David Brown',    3, 'Sales',       65000.00,  '2023-01-10', 'david@example.com'),
  ('Eve Davis',      4, 'HR',          58000.00,  '2019-06-05', 'eve@example.com'),
  ('Frank Wilson',   5, 'Finance',    102000.00,  '2018-09-12', 'frank@example.com'),
  ('Grace Lee',      1, 'Engineering',115000.00,  '2020-04-22', 'grace@example.com'),
  ('Henry Taylor',   2, 'Marketing',   68000.00,  '2023-08-30', 'henry@example.com'),
  ('Iris Martinez',  3, 'Sales',       75000.00,  '2022-12-01', 'iris@example.com'),
  ('Jack Anderson',  5, 'Finance',     89000.00,  '2021-10-15', 'jack@example.com'),
  ('Karen Thomas',   4, 'HR',          62000.00,  '2024-02-01', 'karen@example.com'),
  ('Leo Harris',     1, 'Engineering', 98000.00,  '2023-11-05', 'leo@example.com')
ON CONFLICT DO NOTHING;


-- ── 3. Row Level Security ─────────────────────────────────────────────────────

ALTER TABLE departments ENABLE ROW LEVEL SECURITY;
ALTER TABLE employees   ENABLE ROW LEVEL SECURITY;

-- Allow public read access (the execute_safe_query function runs as SECURITY DEFINER,
-- so RLS on individual tables is still honoured for direct table access).
DROP POLICY IF EXISTS "Allow public read on departments" ON departments;
CREATE POLICY "Allow public read on departments"
  ON departments FOR SELECT USING (true);

DROP POLICY IF EXISTS "Allow public read on employees" ON employees;
CREATE POLICY "Allow public read on employees"
  ON employees FOR SELECT USING (true);


-- ── 4. Schema introspection function ─────────────────────────────────────────
--
-- Returns a JSONB object with all public tables and their columns.
-- Used by the Next.js API to build the prompt for OpenAI.

CREATE OR REPLACE FUNCTION get_schema_info()
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  result JSONB;
BEGIN
  SELECT jsonb_build_object(
    'tables',
    jsonb_agg(
      jsonb_build_object(
        'tableName', t.table_name,
        'columns', (
          SELECT jsonb_agg(
            jsonb_build_object(
              'columnName', c.column_name,
              'dataType',   c.data_type,
              'isNullable', c.is_nullable = 'YES'
            )
            ORDER BY c.ordinal_position
          )
          FROM information_schema.columns c
          WHERE c.table_schema = 'public'
            AND c.table_name   = t.table_name
        )
      )
      ORDER BY t.table_name
    )
  )
  INTO result
  FROM information_schema.tables t
  WHERE t.table_schema = 'public'
    AND t.table_type   = 'BASE TABLE'
    -- Exclude internal / PostGIS tables
    AND t.table_name NOT IN ('spatial_ref_sys', 'schema_migrations');

  RETURN COALESCE(result, '{}'::JSONB);
END;
$$;


-- ── 5. Safe query executor function ──────────────────────────────────────────
--
-- Executes an arbitrary SELECT query and returns the rows as a JSONB array.
-- The Next.js API validates the SQL *before* calling this function; this
-- function performs a secondary guard as a defence-in-depth measure.

CREATE OR REPLACE FUNCTION execute_safe_query(query_text TEXT)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  result    JSONB;
  normalized TEXT;
BEGIN
  -- Secondary server-side safety check
  normalized := upper(trim(query_text));

  IF NOT (normalized LIKE 'SELECT%') THEN
    RAISE EXCEPTION 'Only SELECT queries are permitted.';
  END IF;

  -- Reject dangerous keywords (defence in depth)
  IF normalized ~ '\m(DROP|DELETE|UPDATE|INSERT|ALTER|CREATE|TRUNCATE|EXECUTE|GRANT|REVOKE|COPY|MERGE)\M' THEN
    RAISE EXCEPTION 'Query contains a forbidden keyword.';
  END IF;

  -- Execute the query and aggregate results into a JSON array
  EXECUTE format(
    'SELECT COALESCE(jsonb_agg(row_to_json(t)), ''[]''::jsonb) FROM (%s) t',
    query_text
  ) INTO result;

  RETURN COALESCE(result, '[]'::JSONB);

EXCEPTION
  WHEN OTHERS THEN
    -- Re-raise with a clean message (avoids leaking internal details)
    RAISE EXCEPTION 'Query failed: %', SQLERRM;
END;
$$;


-- ── 6. Permissions ───────────────────────────────────────────────────────────

-- Allow both anonymous and authenticated callers to use the RPC functions.
-- The service-role key (used server-side) bypasses this, but it's good practice.
GRANT EXECUTE ON FUNCTION get_schema_info()           TO anon, authenticated;
GRANT EXECUTE ON FUNCTION execute_safe_query(TEXT)    TO anon, authenticated;


-- =============================================================================
-- Setup complete!
-- You can verify by running:
--   SELECT * FROM employees;
--   SELECT get_schema_info();
--   SELECT execute_safe_query('SELECT name, salary FROM employees LIMIT 3');
-- =============================================================================
