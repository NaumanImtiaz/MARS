const SUPABASE_URL = import.meta.env.VITE_SUPABASE_URL?.replace(/\/+$/, '');
const SUPABASE_ANON_KEY = import.meta.env.VITE_SUPABASE_ANON_KEY;
const SESSION_KEY = 'trex.supabase.session';

export const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/+$/, '');
export const isSupabaseConfigured = Boolean(SUPABASE_URL && SUPABASE_ANON_KEY);

function readSession() {
  const raw = window.localStorage.getItem(SESSION_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    window.localStorage.removeItem(SESSION_KEY);
    return null;
  }
}

function storeSession(session) {
  if (session?.access_token) {
    window.localStorage.setItem(SESSION_KEY, JSON.stringify(session));
  } else {
    window.localStorage.removeItem(SESSION_KEY);
  }
}

async function authRequest(path, body, accessToken) {
  const response = await fetch(`${SUPABASE_URL}/auth/v1/${path}`, {
    method: 'POST',
    headers: {
      apikey: SUPABASE_ANON_KEY,
      'Content-Type': 'application/json',
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
    },
    body: JSON.stringify(body),
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload.msg || payload.message || payload.error_description || payload.error || 'Supabase authentication failed.');
  }
  return payload;
}

let refreshInFlight;

async function refreshSession(session) {
  if (!session.refresh_token) {
    storeSession(null);
    return null;
  }
  if (!refreshInFlight) {
    refreshInFlight = authRequest('token?grant_type=refresh_token', {
      refresh_token: session.refresh_token,
    }).then((updated) => {
      const saved = { ...updated, expires_at: Math.floor(Date.now() / 1000) + updated.expires_in };
      storeSession(saved);
      return saved;
    }).catch((error) => {
      storeSession(null);
      throw error;
    }).finally(() => {
      refreshInFlight = null;
    });
  }
  return refreshInFlight;
}

export async function getSession() {
  if (!isSupabaseConfigured) return null;
  const session = readSession();
  if (!session?.access_token) return null;
  if ((session.expires_at || 0) <= Math.floor(Date.now() / 1000) + 60) {
    return refreshSession(session);
  }
  return session;
}

export async function getAccessToken() {
  const session = await getSession();
  return session?.access_token || null;
}

export async function apiFetch(input, options = {}) {
  const token = await getAccessToken();
  const headers = new Headers(options.headers || {});
  if (token) headers.set('Authorization', `Bearer ${token}`);
  return fetch(input, { ...options, headers });
}

export async function signInWithPassword(email, password) {
  const session = await authRequest('token?grant_type=password', { email, password });
  const saved = { ...session, expires_at: Math.floor(Date.now() / 1000) + session.expires_in };
  storeSession(saved);
  return saved;
}

export async function signUp(email, password) {
  const result = await authRequest('signup', { email, password });
  if (result.access_token) {
    const saved = { ...result, expires_at: Math.floor(Date.now() / 1000) + result.expires_in };
    storeSession(saved);
    return { session: saved, user: result.user };
  }
  return { session: null, user: result.user };
}

export async function signOut() {
  const session = readSession();
  try {
    if (session?.access_token && isSupabaseConfigured) {
      await authRequest('logout', {}, session.access_token);
    }
  } finally {
    storeSession(null);
  }
}
