export default function Header({ stats, balance, status, mode = 'virtual' }) {
  const positive = status === 'LIVE';
  const equityLabel = mode === 'alpaca_live' ? 'Alpaca Live Equity' : mode === 'alpaca_paper' ? 'Alpaca Paper Equity' : 'Virtual Equity';

  return (
    <header className="glass-panel grid-scan relative overflow-hidden rounded-2xl border border-[#2a2e39] p-4 shadow-panel">
      <div className="absolute inset-0 bg-gradient-to-r from-cyan-500/5 via-transparent to-teal-500/5" />
      <div className="relative flex items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2 rounded-full border border-cyan-500/40 bg-[#131722]/80 px-3 py-1.5 text-[10px] font-semibold uppercase tracking-[0.28em] text-cyan-300">
            <span className={`status-dot ${positive ? '' : 'bg-rose-400 shadow-[0_0_10px_rgba(244,63,94,0.9)]'}`} />
            {status}
          </div>
          <div>
            <div className="text-[10px] uppercase tracking-[0.35em] text-slate-400">Trading Expert</div>
            <div className="mt-1 text-2xl font-black tracking-[0.12em] text-slate-100 terminal-text">TREX</div>
          </div>
        </div>

        <div className="flex items-center gap-4">
          <div className="rounded-xl border border-[#2a2e39] bg-[#131722]/80 px-4 py-3 text-right shadow-[inset_0_1px_0_rgba(255,255,255,0.04)]">
            <div className="text-[10px] uppercase tracking-[0.28em] text-slate-400">{equityLabel}</div>
            <div className="mt-1 text-2xl font-bold text-emerald-400">${balance.toLocaleString()}</div>
          </div>
          <div className="rounded-xl border border-[#2a2e39] bg-[#131722]/80 px-4 py-3 text-right shadow-[inset_0_1px_0_rgba(255,255,255,0.04)]">
            <div className="text-[10px] uppercase tracking-[0.28em] text-slate-400">Bias</div>
            <div className="mt-1 text-lg font-semibold text-cyan-300">Long Momentum</div>
          </div>
        </div>
      </div>

      <div className="relative mt-5 grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-7">
        {stats.map((stat) => (
          <div key={stat.label} className="rounded-xl border border-[#2a2e39] bg-[#131722]/70 px-3 py-2 shadow-[inset_0_1px_0_rgba(255,255,255,0.03)]">
            <div className="text-[10px] uppercase tracking-[0.24em] text-slate-400">{stat.label}</div>
            <div className={`mt-2 text-lg font-semibold ${stat.positive ? 'text-emerald-400' : 'text-cyan-300'}`}>
              {stat.value}
            </div>
          </div>
        ))}
      </div>
    </header>
  );
}
