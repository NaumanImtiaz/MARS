export default function AgentChatFeed({ messages }) {
  const toneClasses = {
    bullish: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200',
    bearish: 'border-rose-500/30 bg-rose-500/10 text-rose-200',
    neutral: 'border-cyan-500/30 bg-cyan-500/10 text-cyan-200',
    cautious: 'border-amber-500/30 bg-amber-500/10 text-amber-200',
  };

  return (
    <div className="glass-panel flex h-full flex-col rounded-2xl border border-slate-700/80 p-4">
      <div className="mb-3 flex items-center justify-between">
        <div>
          <div className="text-[10px] uppercase tracking-[0.3em] text-slate-400">AI Agent Board</div>
          <div className="mt-1 text-xl font-bold text-cyan-300">Debate Stream</div>
        </div>
        <div className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2 py-1 text-[10px] uppercase tracking-[0.2em] text-cyan-200">
          LIVE
        </div>
      </div>

      <div className="max-h-[350px] space-y-3 overflow-y-auto pr-1">
        {messages.map((entry, index) => (
          <div
            key={`${entry.agent}-${index}`}
            className={`rounded-xl border p-3 ${toneClasses[entry.tone] || 'border-cyan-500/30 bg-cyan-500/10 text-cyan-200'}`}
          >
            <div className="mb-1 flex items-center justify-between gap-3">
              <div className="text-xs font-semibold uppercase tracking-[0.18em]">{entry.agent}</div>
              <div className="text-[10px] uppercase tracking-[0.18em] opacity-80">{new Date(entry.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</div>
            </div>
            <p className="text-sm leading-relaxed text-slate-100/90">{entry.message}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
