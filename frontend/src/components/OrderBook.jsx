import { useState } from 'react';

const money = (value) => value == null
  ? '—'
  : `${value < 0 ? '-' : ''}$${Math.abs(value).toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
const price = (value) => value == null
  ? '—'
  : `$${Number(value).toLocaleString(undefined, { maximumFractionDigits: 4 })}`;

export default function OrderBook({ positions, pnl, trades = [], historyError = '' }) {
  const [tab, setTab] = useState('positions');

  return (
    <div className="glass-panel flex h-full flex-col rounded-2xl border border-slate-700/80 p-4">
      <div className="mb-3 flex items-center justify-between">
        <div>
          <div className="text-[10px] uppercase tracking-[0.3em] text-slate-400">Execution Desk</div>
          <div className="mt-1 text-xl font-bold text-emerald-300">Order Book</div>
        </div>
        <div className="text-right">
          <div className="text-[10px] uppercase tracking-[0.18em] text-slate-400">PnL</div>
          <div className={`mt-1 text-lg font-bold ${pnl >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
            {pnl >= 0 ? '+' : '-'}${Math.abs(pnl).toLocaleString()}
          </div>
        </div>
      </div>

      <div className="mb-3 flex gap-2 border-b border-slate-700/70 pb-2">
        {[
          { id: 'positions', label: 'Positions' },
          { id: 'history', label: 'History' },
        ].map((item) => (
          <button
            key={item.id}
            onClick={() => setTab(item.id)}
            className={`rounded-lg px-3 py-1.5 text-[10px] font-semibold uppercase tracking-[0.18em] ${
              tab === item.id ? 'bg-cyan-500/10 text-cyan-200' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === 'positions' ? (
        <div className="rounded-xl border border-slate-700/80 bg-slate-900/50 p-3">
          <div className="mb-2 text-[10px] uppercase tracking-[0.2em] text-slate-400">Open Positions</div>
          <div className="space-y-2">
            {positions.length ? positions.map((position) => (
              <div key={position.symbol} className="rounded-lg border border-slate-700/70 bg-slate-950/40 px-2 py-2">
                <div className="flex items-center justify-between">
                  <div>
                    <div className="text-sm font-semibold text-slate-100">{position.symbol}</div>
                    <div className="text-[10px] uppercase tracking-[0.18em] text-slate-400">
                      {position.side} · entry {price(position.avg_price)}
                    </div>
                    <div className="mt-1 text-[10px] text-slate-500">
                      Last {price(position.current_price ?? position.price)} · Value {money(position.market_value ?? position.value)}
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="text-sm font-medium text-cyan-300">{position.qty} sh</div>
                    <div className={`text-[10px] ${position.pnl >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {money(position.unrealized_pl ?? position.pnl)}
                      {position.unrealized_plpc != null
                        ? ` (${(Number(position.unrealized_plpc) * 100).toFixed(2)}%)`
                        : ''}
                    </div>
                  </div>
                </div>
                <div className="mt-2 flex gap-4 text-[10px]">
                  <span className="text-rose-300">SL {price(position.stop_loss)}</span>
                  <span className="text-emerald-300">TP {price(position.take_profit)}</span>
                </div>
              </div>
            )) : <div className="py-4 text-center text-xs text-slate-500">No open positions.</div>}
          </div>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-700/80 bg-slate-900/50 p-3">
          <div className="mb-2 text-[10px] uppercase tracking-[0.2em] text-slate-400">Trade History · newest first</div>
          {trades.length ? (
            <table className="w-full min-w-[610px] text-left text-[10px]">
              <thead className="text-slate-500">
                <tr>
                  <th className="pb-2 pr-3 font-medium">Trade</th>
                  <th className="pb-2 pr-3 font-medium">Entry</th>
                  <th className="pb-2 pr-3 font-medium">Exit</th>
                  <th className="pb-2 pr-3 font-medium">SL / TP</th>
                  <th className="pb-2 text-right font-medium">Realized P/L</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {trades.map((trade) => (
                  <tr key={trade.id}>
                    <td className="py-2 pr-3">
                      <div className="font-semibold text-slate-200">{trade.side} {trade.symbol}</div>
                      <div className="mt-0.5 text-slate-500">
                        {trade.qty} · {trade.time ? new Date(trade.time).toLocaleString() : ''}
                      </div>
                    </td>
                    <td className="py-2 pr-3 text-slate-300">{price(trade.entry_price)}</td>
                    <td className="py-2 pr-3 text-slate-300">{price(trade.exit_price)}</td>
                    <td className="whitespace-nowrap py-2 pr-3">
                      <span className="text-rose-300">{price(trade.stop_loss)}</span>
                      <span className="px-1 text-slate-600">/</span>
                      <span className="text-emerald-300">{price(trade.take_profit)}</span>
                    </td>
                    <td className={`py-2 text-right font-semibold ${trade.realized_pnl >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                      {money(trade.realized_pnl)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : historyError
            ? <div role="alert" className="py-4 text-center text-xs text-rose-300">{historyError}</div>
            : <div className="py-4 text-center text-xs text-slate-500">No trades in this account yet.</div>}
        </div>
      )}
    </div>
  );
}
