import { useState } from 'react';
import { Activity, LoaderCircle } from 'lucide-react';
import { isSupabaseConfigured, signInWithPassword, signUp } from '../lib/supabase';

export default function AuthScreen({ onAuthenticated }) {
  const [mode, setMode] = useState('sign-in');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    setNotice('');
    try {
      if (mode === 'sign-in') {
        onAuthenticated(await signInWithPassword(email, password));
      } else {
        const result = await signUp(email, password);
        if (result.session) {
          onAuthenticated(result.session);
        } else {
          setNotice('Account created. Check your email to confirm your address, then sign in.');
          setMode('sign-in');
        }
      }
    } catch (authError) {
      setError(authError.message || 'Authentication failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="relative flex min-h-screen items-center justify-center overflow-hidden bg-[#131722] px-4 py-10 text-slate-100">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_top,rgba(38,166,154,0.16),transparent_35%)]" />
      <section className="glass-panel relative w-full max-w-md rounded-2xl p-7 shadow-panel">
        <div className="mb-7 flex items-center gap-3">
          <div className="rounded-xl border border-cyan-500/30 bg-cyan-500/10 p-2 text-cyan-300">
            <Activity className="h-5 w-5" />
          </div>
          <div>
            <div className="text-xs font-semibold uppercase tracking-[0.3em] text-cyan-300">TREX Terminal</div>
            <h1 className="mt-1 text-xl font-bold">{mode === 'sign-in' ? 'Welcome back' : 'Create your account'}</h1>
          </div>
        </div>

        {!isSupabaseConfigured ? (
          <p role="alert" className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-sm text-amber-200">
            Set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY in frontend/.env, then restart Vite.
          </p>
        ) : (
          <form onSubmit={submit} className="space-y-4">
            <label className="block text-xs font-medium uppercase tracking-[0.16em] text-slate-400">
              Email
              <input
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                className="mt-2 w-full rounded-xl border border-slate-700 bg-slate-900/70 px-3 py-3 text-sm normal-case tracking-normal text-slate-100 outline-none focus:border-cyan-500/60"
              />
            </label>
            <label className="block text-xs font-medium uppercase tracking-[0.16em] text-slate-400">
              Password
              <input
                type="password"
                autoComplete={mode === 'sign-in' ? 'current-password' : 'new-password'}
                minLength={6}
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                className="mt-2 w-full rounded-xl border border-slate-700 bg-slate-900/70 px-3 py-3 text-sm normal-case tracking-normal text-slate-100 outline-none focus:border-cyan-500/60"
              />
            </label>

            {error ? <p role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-200">{error}</p> : null}
            {notice ? <p role="status" className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-sm text-emerald-200">{notice}</p> : null}

            <button
              type="submit"
              disabled={busy}
              className="flex w-full items-center justify-center gap-2 rounded-xl border border-cyan-500/40 bg-cyan-500/10 px-4 py-3 text-xs font-semibold uppercase tracking-[0.2em] text-cyan-200 transition hover:bg-cyan-500/20 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {busy ? <LoaderCircle className="h-4 w-4 animate-spin" /> : null}
              {busy ? 'Please wait' : mode === 'sign-in' ? 'Sign in' : 'Create account'}
            </button>
            <button
              type="button"
              onClick={() => {
                setMode(mode === 'sign-in' ? 'sign-up' : 'sign-in');
                setError('');
                setNotice('');
              }}
              className="w-full py-2 text-sm text-slate-400 transition hover:text-cyan-200"
            >
              {mode === 'sign-in' ? 'New to TREX? Create an account' : 'Already registered? Sign in'}
            </button>
          </form>
        )}
      </section>
    </main>
  );
}
