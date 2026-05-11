// =============================================================================
// Supabase clients
//
// Two clients are exported:
//   • supabase      — uses the anon key; safe for browser-side usage.
//   • supabaseAdmin — uses the service-role key; ONLY used server-side.
//                     Never import this in client components.
// =============================================================================

import { createClient } from '@supabase/supabase-js';

function getSupabaseConfig() {
  const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const supabaseAnonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
  const supabaseServiceKey = process.env.SUPABASE_SERVICE_ROLE_KEY;

  if (!supabaseUrl || !supabaseAnonKey) {
    throw new Error(
      'Missing NEXT_PUBLIC_SUPABASE_URL or NEXT_PUBLIC_SUPABASE_ANON_KEY environment variables.'
    );
  }

  if (!supabaseServiceKey) {
    throw new Error('Missing SUPABASE_SERVICE_ROLE_KEY environment variable.');
  }

  return { supabaseUrl, supabaseAnonKey, supabaseServiceKey };
}

/**
 * Public Supabase client — respects Row Level Security policies.
 * Safe to instantiate in browser and server components.
 */
export function getSupabaseClient() {
  const { supabaseUrl, supabaseAnonKey } = getSupabaseConfig();
  return createClient(supabaseUrl, supabaseAnonKey);
}

/**
 * Admin Supabase client — bypasses Row Level Security.
 * MUST only be used inside API routes (server-side).
 * Requires SUPABASE_SERVICE_ROLE_KEY to be set.
 */
export function getSupabaseAdminClient() {
  const { supabaseUrl, supabaseServiceKey } = getSupabaseConfig();
  return createClient(supabaseUrl, supabaseServiceKey, {
    auth: {
      // Disable automatic session persistence for server-side usage
      persistSession: false,
      autoRefreshToken: false,
    },
  });
}
