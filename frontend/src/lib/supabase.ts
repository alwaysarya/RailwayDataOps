import { createClient, type Session, type SupabaseClient, type User } from '@supabase/supabase-js';

const url = ((import.meta as any)?.env?.VITE_SUPABASE_URL as string | undefined)?.trim() || '';
const anonKey =
  ((import.meta as any)?.env?.VITE_SUPABASE_ANON_KEY as string | undefined)?.trim() || '';

/**
 * Shared storage key. The legacy Jinja screens read the same session so both
 * UI surfaces use one Supabase login (see static/js/auth.js).
 */
export const AUTH_STORAGE_KEY = 'railguard-auth';

export const isSupabaseConfigured = Boolean(url && anonKey);

/**
 * Local-only escape hatch for running the SPA without a Supabase project.
 * Set `VITE_AUTH_DISABLED=true` and `AUTH_REQUIRED=false` on the backend.
 *
 * The flag is gated on `import.meta.env.DEV`, which Vite statically replaces
 * with `false` in production builds. A production bundle therefore cannot
 * enable the bypass even if the variable leaks into the build environment.
 */
const authDisabledFlag =
  (((import.meta as any)?.env?.VITE_AUTH_DISABLED as string | undefined) || '')
    .trim()
    .toLowerCase() === 'true';

export const isAuthDisabled = import.meta.env.DEV && authDisabledFlag;

export const supabase: SupabaseClient | null = isSupabaseConfigured
  ? createClient(url, anonKey, {
      auth: {
        storageKey: AUTH_STORAGE_KEY,
        persistSession: true,
        autoRefreshToken: true,
        detectSessionInUrl: false,
      },
    })
  : null;

export const supabaseProjectUrl = url;

export function displayName(user: User | null | undefined): string {
  if (!user) return '';
  const meta = (user.user_metadata || {}) as Record<string, unknown>;
  const full = typeof meta.full_name === 'string' ? meta.full_name.trim() : '';
  const name = typeof meta.name === 'string' ? meta.name.trim() : '';
  if (full) return full;
  if (name) return name;
  return user.email ? user.email.split('@')[0] : 'User';
}

export async function getAccessToken(): Promise<string | null> {
  if (!supabase) return null;
  try {
    const { data, error } = await supabase.auth.getSession();
    if (error) return null;
    const session: Session | null = data.session;
    if (!session) return null;
    if (session.expires_at && session.expires_at * 1000 <= Date.now() + 15000) {
      const refreshed = await supabase.auth.refreshSession();
      return refreshed.data.session?.access_token ?? session.access_token;
    }
    return session.access_token;
  } catch {
    return null;
  }
}
