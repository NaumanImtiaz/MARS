import { useEffect, useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import { AlertTriangle, Bot, ChevronRight, Loader2, Send, Sparkles } from 'lucide-react';
import { API_URL, apiFetch } from '../lib/supabase';

const agentTheme = {
  Nova: {
    accent: 'text-teal-300 border-teal-400/40 bg-teal-500/10',
    badge: 'bg-teal-500/10 text-teal-200 border-teal-400/30',
    glow: 'shadow-[0_0_30px_rgba(45,212,191,0.18)]',
  },
  Orion: {
    accent: 'text-rose-300 border-rose-400/40 bg-rose-500/10',
    badge: 'bg-rose-500/10 text-rose-200 border-rose-400/30',
    glow: 'shadow-[0_0_30px_rgba(251,113,133,0.16)]',
  },
  Cipher: {
    accent: 'text-cyan-300 border-cyan-400/40 bg-cyan-500/10',
    badge: 'bg-cyan-500/10 text-cyan-200 border-cyan-400/30',
    glow: 'shadow-[0_0_30px_rgba(34,211,238,0.18)]',
  },
};

export default function AgentDebate() {
  const [headline, setHeadline] = useState('Fed signals larger rate-cut path as inflation cools below expectations');
  const [debate, setDebate] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const fetchDebate = async () => {
    setLoading(true);
    setError('');

    try {
      const response = await apiFetch(`${API_URL}/api/ai/debate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ headline, symbols: ['AAPL', 'TSLA', 'BTC'] }),
      });

      if (!response.ok) {
        throw new Error('Unable to generate AI debate');
      }

      const payload = await response.json();
      setDebate(payload);
    } catch (fetchError) {
      setError(fetchError.message || 'Debate service unavailable');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDebate();
  }, []);

  const chatMessages = useMemo(() => {
    if (!debate?.rounds) return [];
    return debate.rounds.flatMap((round) => round);
  }, [debate]);

  const consensusValue = debate ? Math.round((debate.consensus || 0) * 100) : 0;

  return (
    <div className="glass-panel rounded-2xl border border-[#2a2e39] bg-[#1e222d]/90 p-4 shadow-panel">
      <div className="mb-4 flex items-center justify-between border-b border-[#2a2e39] pb-3">
        <div>
          <div className="text-[10px] uppercase tracking-[0.32em] text-slate-400">AI Multi-Agent</div>
          <div className="mt-1 text-xl font-bold text-cyan-300">Debate Engine</div>
        </div>
        <div className="flex items-center gap-2 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-1 text-[10px] uppercase tracking-[0.2em] text-cyan-200">
          <Sparkles className="h-3.5 w-3.5" />
          live
        </div>
      </div>

      <div className="mb-4 grid gap-3 md:grid-cols-3">
        {['Nova', 'Orion', 'Cipher'].map((agent) => (
          <div key={agent} className={`rounded-xl border p-3 ${agentTheme[agent].accent}`}>
            <div className="flex items-center justify-between">
              <div className="text-xs font-semibold uppercase tracking-[0.2em]">{agent}</div>
              <div className={`rounded-full border px-2 py-0.5 text-[9px] uppercase tracking-[0.18em] ${agentTheme[agent].badge}`}>
                {agent === 'Nova' ? 'Bull' : agent === 'Orion' ? 'Bear' : 'Arbiter'}
              </div>
            </div>
            <div className="mt-2 flex items-center gap-2 text-sm text-slate-100/90">
              <Bot className="h-4 w-4" />
              {agent === 'Nova' ? 'Momentum focus' : agent === 'Orion' ? 'Risk filter' : 'Consensus logic'}
            </div>
          </div>
        ))}
      </div>

      <div className="mb-4 rounded-xl border border-[#2a2e39] bg-[#131722]/80 p-3">
        <div className="mb-2 flex items-center justify-between text-[10px] uppercase tracking-[0.2em] text-slate-400">
          <span>Consensus</span>
          <span>{consensusValue}%</span>
        </div>
        <div className="h-2.5 overflow-hidden rounded-full bg-slate-800">
          <motion.div
            initial={{ width: 0 }}
            animate={{ width: `${consensusValue}%` }}
            className="h-full rounded-full bg-gradient-to-r from-cyan-400 via-teal-400 to-emerald-400"
          />
        </div>
      </div>

      <div className="mb-4 space-y-3 rounded-xl border border-[#2a2e39] bg-[#131722]/70 p-3">
        <textarea
          value={headline}
          onChange={(event) => setHeadline(event.target.value)}
          rows={3}
          className="w-full resize-none rounded-xl border border-[#2a2e39] bg-[#0f172a]/80 p-3 text-sm text-slate-100 outline-none placeholder:text-slate-500"
          placeholder="Paste a headline for the AI debate..."
        />
        <button
          onClick={fetchDebate}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg border border-cyan-500/40 bg-cyan-500/10 px-3 py-2 text-[10px] font-semibold uppercase tracking-[0.2em] text-cyan-200 transition hover:bg-cyan-500/20 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
          {loading ? 'Analyzing' : 'Run Debate'}
        </button>
      </div>

      {error ? (
        <div className="mb-4 flex items-start gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-200">
          <AlertTriangle className="mt-0.5 h-4 w-4" />
          {error}
        </div>
      ) : null}

      <div className="max-h-[360px] space-y-3 overflow-y-auto pr-1">
        {chatMessages.length > 0 ? (
          chatMessages.map((entry, index) => (
            <motion.div
              key={`${entry.agent}-${index}`}
              initial={{ opacity: 0, x: 16 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: index * 0.05 }}
              className={`rounded-xl border p-3 ${agentTheme[entry.agent]?.accent || 'border-cyan-500/30 bg-cyan-500/10 text-cyan-200'} ${agentTheme[entry.agent]?.glow || ''}`}
            >
              <div className="mb-1 flex items-center justify-between gap-3">
                <div className="text-[10px] font-semibold uppercase tracking-[0.2em]">{entry.agent}</div>
                <div className="text-[9px] uppercase tracking-[0.18em] text-slate-400">{new Date(entry.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</div>
              </div>
              <p className="text-sm leading-relaxed text-slate-100/90">{entry.message}</p>
            </motion.div>
          ))
        ) : (
          <div className="rounded-xl border border-[#2a2e39] bg-[#131722]/70 p-4 text-sm text-slate-300">
            Waiting for the market debate to initialize...
          </div>
        )}
      </div>

      {debate?.final_verdict ? (
        <div className="mt-4 rounded-xl border border-cyan-500/30 bg-cyan-500/10 p-3">
          <div className="mb-2 flex items-center gap-2 text-[10px] uppercase tracking-[0.22em] text-cyan-200">
            <ChevronRight className="h-3.5 w-3.5" />
            Final verdict
          </div>
          <div className="text-sm leading-relaxed text-slate-100/90">{debate.final_verdict}</div>
        </div>
      ) : null}
    </div>
  );
}
