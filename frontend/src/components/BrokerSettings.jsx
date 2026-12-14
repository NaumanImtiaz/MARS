import { useEffect, useState } from 'react';
import { AlertTriangle, LoaderCircle, ShieldCheck } from 'lucide-react';
import { API_URL, apiFetch } from '../lib/supabase';

const modes = [
  { value: 'virtual', label: 'Virtual' },
  { value: 'alpaca_paper', label: 'Alpaca Paper' },
  { value: 'alpaca_live', label: 'Alpaca Live' },
];

export default function BrokerSettings({ onModeChange }) {
  const [mode, setMode] = useState('virtual');
  const [draftMode, setDraftMode] = useState('virtual');
  const [hasSavedCredentials, setHasSavedCredentials] = useState(false);
  const [apiKey, setApiKey] = useState('');
  const [apiSecret, setApiSecret] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    apiFetch(`${API_URL}/api/broker/config`)
      .then(async (response) => {
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail || 'Unable to load broker settings.');
        setMode(data.mode);
        setDraftMode(data.mode);
        setHasSavedCredentials(data.has_saved_credentials);
        onModeChange(data.mode);
      })
      .catch((loadError) => setError(loadError.message || 'Unable to load broker settings.'));
  }, []);

  const chooseMode = (nextMode) => {
    setError('');
    setNotice('');
    if (nextMode === 'alpaca_live' && mode !== 'alpaca_live') {
      const confirmed = window.confirm(
        'LIVE TRADING WARNING: Orders will be sent to your real Alpaca brokerage account and may use real money. TREX cannot reverse executed trades. Confirm only if these are your Alpaca Live API credentials and you understand the risk.'
      );
      if (!confirmed) return;
    }
    setDraftMode(nextMode);
  };

  const saveConfig = async (includeKeys) => {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const response = await apiFetch(`${API_URL}/api/broker/config`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          mode: draftMode,
          ...(includeKeys && apiKey ? { api_key: apiKey } : {}),
          ...(includeKeys && apiSecret ? { api_secret: apiSecret } : {}),
        }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Unable to save broker settings.');
      setMode(data.mode);
      setDraftMode(data.mode);
      setHasSavedCredentials(data.has_saved_credentials);
      onModeChange(data.mode);
      setApiKey('');
      setApiSecret('');
      setNotice(includeKeys ? 'Alpaca credentials encrypted and saved.' : 'Trading mode updated.');
    } catch (saveError) {
      setError(saveError.message || 'Unable to save broker settings.');
    } finally {
      setBusy(false);
    }
  };

  const alpacaSelected = draftMode === 'alpaca_paper' || draftMode === 'alpaca_live';

  return (
    <section className="glass-panel rounded-2xl border border-slate-700/80 p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="text-[10px] uppercase tracking-[0.3em] text-slate-400">Broker Settings</div>
          <div className="mt-1 text-sm font-semibold text-slate-100">Execution & market data mode</div>
        </div>
        {hasSavedCredentials && alpacaSelected ? (
          <div className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-[10px] uppercase tracking-[0.16em] text-emerald-200">
            <ShieldCheck className="h-3.5 w-3.5" />
            Credentials saved
          </div>
        ) : null}
      </div>

      <label className="mt-4 block text-[10px] uppercase tracking-[0.2em] text-slate-400">
        Trading mode
        <select
          value={draftMode}
          onChange={(event) => chooseMode(event.target.value)}
          className="mt-2 w-full rounded-xl border border-slate-700 bg-slate-900/70 px-3 py-2.5 text-sm normal-case tracking-normal text-slate-100 outline-none focus:border-cyan-500/60"
        >
          {modes.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
        </select>
      </label>

      {draftMode === 'alpaca_live' ? (
        <div className="mt-3 flex items-start gap-2 rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs leading-relaxed text-rose-100">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          Live mode places real orders in your brokerage account. Verify your Live API credentials before saving.
        </div>
      ) : null}

      {alpacaSelected ? (
        <div className="mt-4 space-y-3">
          <label className="block text-[10px] uppercase tracking-[0.2em] text-slate-400">
            Alpaca API Key
            <input
              type="password"
              autoComplete="off"
              value={apiKey}
              onChange={(event) => setApiKey(event.target.value)}
              placeholder={hasSavedCredentials ? 'Leave blank to keep saved key' : 'Enter API key'}
              className="mt-2 w-full rounded-xl border border-slate-700 bg-slate-900/70 px-3 py-2.5 text-sm normal-case tracking-normal text-slate-100 outline-none focus:border-cyan-500/60"
            />
          </label>
          <label className="block text-[10px] uppercase tracking-[0.2em] text-slate-400">
            Alpaca Secret Key
            <input
              type="password"
              autoComplete="new-password"
              value={apiSecret}
              onChange={(event) => setApiSecret(event.target.value)}
              placeholder={hasSavedCredentials ? 'Leave blank to keep saved secret' : 'Enter secret key'}
              className="mt-2 w-full rounded-xl border border-slate-700 bg-slate-900/70 px-3 py-2.5 text-sm normal-case tracking-normal text-slate-100 outline-none focus:border-cyan-500/60"
            />
          </label>
          <button
            type="button"
            disabled={busy}
            onClick={() => saveConfig(true)}
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl border border-cyan-500/40 bg-cyan-500/10 px-3 py-2.5 text-xs font-semibold uppercase tracking-[0.2em] text-cyan-200 transition hover:bg-cyan-500/20 disabled:opacity-60"
          >
            {busy ? <LoaderCircle className="h-4 w-4 animate-spin" /> : null}
            Save Keys
          </button>
        </div>
      ) : null}

      {draftMode !== mode ? (
        <button
          type="button"
          disabled={busy}
          onClick={() => saveConfig(false)}
          className="mt-3 inline-flex w-full items-center justify-center gap-2 rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-3 py-2.5 text-xs font-semibold uppercase tracking-[0.2em] text-emerald-200 transition hover:bg-emerald-500/20 disabled:opacity-60"
        >
          {busy ? <LoaderCircle className="h-4 w-4 animate-spin" /> : null}
          Save Mode
        </button>
      ) : null}

      {error ? <p role="alert" className="mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 p-2.5 text-xs text-rose-200">{error}</p> : null}
      {notice ? <p role="status" className="mt-3 rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-2.5 text-xs text-emerald-200">{notice}</p> : null}
    </section>
  );
}
