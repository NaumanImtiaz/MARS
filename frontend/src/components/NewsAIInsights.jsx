export default function NewsAIInsights({ newsEvent, aiPredictions }) {
  const newsHeadline = newsEvent?.headline || 'AI model is awaiting the next macro catalyst.';
  const newsBias = newsEvent?.bias || 'neutral';
  const color =
    newsBias === 'bullish'
      ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200'
      : newsBias === 'bearish'
        ? 'border-rose-500/30 bg-rose-500/10 text-rose-200'
        : 'border-cyan-500/30 bg-cyan-500/10 text-cyan-200';

  return (
    <div className="glass-panel rounded-2xl border border-slate-700/80 p-4">
      <div className="text-[10px] uppercase tracking-[0.3em] text-slate-400">News AI Forecast</div>

      <div className={`mt-3 rounded-xl border p-3 ${color}`}>
        <div className="mb-2 flex items-center justify-between gap-2">
          <div className="text-xs font-semibold uppercase tracking-[0.18em]">{newsEvent?.category || 'Macro'}</div>
          <div className="text-[10px] uppercase tracking-[0.18em]">{newsEvent?.source || 'AI Desk'}</div>
        </div>
        <div className="text-sm leading-relaxed text-slate-100/90">{newsHeadline}</div>
      </div>

      <div className="mt-4 space-y-3">
        {aiPredictions.map((signal) => (
          <div key={signal.symbol} className="rounded-xl border border-slate-700/80 bg-slate-900/50 p-3">
            <div className="flex items-center justify-between">
              <div className="text-base font-semibold text-slate-100">{signal.symbol}</div>
              <div className={`text-sm font-semibold ${signal.direction === 'BUY' ? 'text-emerald-400' : signal.direction === 'SELL' ? 'text-rose-400' : 'text-cyan-300'}`}>
                {signal.direction}
              </div>
            </div>
            <div className="mt-2 flex items-center justify-between text-xs uppercase tracking-[0.16em] text-slate-400">
              <span>Confidence</span>
              <span>{signal.confidence.toFixed(1)}%</span>
            </div>
            <div className="mt-2 h-2 rounded-full bg-slate-800">
              <div
                className={`h-2 rounded-full ${signal.direction === 'BUY' ? 'bg-emerald-400' : signal.direction === 'SELL' ? 'bg-rose-400' : 'bg-cyan-400'}`}
                style={{ width: `${Math.min(100, signal.confidence)}%` }}
              />
            </div>
            <div className="mt-2 text-xs text-slate-300">
              Expected move: <span className={signal.expected_move_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}>{signal.expected_move_pct > 0 ? '+' : ''}{signal.expected_move_pct.toFixed(2)}%</span>
            </div>
            <div className="mt-2 text-xs leading-relaxed text-slate-300">{signal.rationale}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
