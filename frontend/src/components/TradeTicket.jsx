import { useState } from 'react';
import { toast } from 'sonner';
import { apiFetch } from '../lib/supabase';

export default function TradeTicket({ symbol, price, account, apiBase, brokerMode = 'virtual', onAccount, onOrderPlaced }) {
  const [qty, setQty] = useState('1');
  const [stopLoss, setStopLoss] = useState('');
  const [takeProfit, setTakeProfit] = useState('');
  const [busy, setBusy] = useState(false);

  const held = account?.positions?.find((p) => p.symbol === symbol)?.qty ?? 0;
  const cash = account?.cash ?? 0;
  const q = parseFloat(qty) || 0;
  const modeLabel = brokerMode === 'alpaca_live' ? 'Alpaca Live' : brokerMode === 'alpaca_paper' ? 'Alpaca Paper' : 'Virtual';

  const send = async (side) => {
    setBusy(true);
    try {
      const res = await apiFetch(`${apiBase}/api/order`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          symbol,
          side,
          qty: q,
          ...(side === 'BUY' && stopLoss ? { stop_loss: Number(stopLoss) } : {}),
          ...(side === 'BUY' && takeProfit ? { take_profit: Number(takeProfit) } : {}),
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Order rejected');
      onAccount(data.account);
      onOrderPlaced?.();
      toast.success(`${side} ${data.order.qty} ${symbol} @ ${data.order.price.toLocaleString()}`);
    } catch (e) {
      toast.error(e.message || 'Order failed');
    } finally {
      setBusy(false);
    }
  };

  const reset = async () => {
    const warning = brokerMode === 'alpaca_live'
      ? 'LIVE ACCOUNT WARNING: This will cancel all open orders and liquidate every position in your Alpaca Live account. This cannot be undone. Continue?'
      : brokerMode === 'alpaca_paper'
        ? 'This will cancel open orders and liquidate all positions in your Alpaca Paper account. Continue?'
        : 'Reset your virtual account to starting cash and clear all trades?';
    if (!window.confirm(warning)) return;
    try {
      const res = await apiFetch(`${apiBase}/api/account/reset`, { method: 'POST' });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Unable to reset account');
      onAccount(data);
      toast.info(brokerMode === 'virtual' ? 'Virtual account reset' : 'Alpaca positions closed');
    } catch (error) {
      toast.error(error.message || 'Unable to reset account');
    }
  };

  return (
    <div className="glass-panel rounded-2xl border border-slate-700/80 p-4">
      <div className="flex items-center justify-between">
        <div className="text-[10px] uppercase tracking-[0.3em] text-slate-400">{modeLabel} Trade · {symbol}</div>
        <div className="rounded-full border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 text-[9px] font-semibold uppercase tracking-[0.2em] text-amber-200">
          {brokerMode === 'alpaca_live' ? 'Real money' : brokerMode === 'alpaca_paper' ? 'Alpaca paper' : 'Virtual money'}
        </div>
      </div>

      <div className="mt-3 grid grid-cols-2 gap-2 text-xs text-slate-300">
        <div>Cash: <span className="text-slate-100">${cash.toLocaleString(undefined, { maximumFractionDigits: 0 })}</span></div>
        <div className="text-right">Held: <span className="text-slate-100">{held} {symbol}</span></div>
      </div>

      <div className="mt-3 flex items-center gap-2">
        <input
          type="number"
          min="0"
          step="any"
          value={qty}
          onChange={(e) => setQty(e.target.value)}
          className="w-full rounded-xl border border-slate-700 bg-slate-900/60 px-3 py-2 text-sm text-slate-100 outline-none"
        />
        <div className="whitespace-nowrap text-xs text-slate-400">
          ≈ {price == null ? '—' : `$${(q * price).toLocaleString(undefined, { maximumFractionDigits: 0 })}`}
        </div>
      </div>

      <div className="mt-3 grid grid-cols-2 gap-2">
        <label className="text-[10px] uppercase tracking-[0.16em] text-slate-400">
          Stop Loss
          <input
            type="number"
            min="0"
            step="any"
            value={stopLoss}
            onChange={(event) => setStopLoss(event.target.value)}
            placeholder="Optional"
            className="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-900/60 px-3 py-2 text-sm normal-case tracking-normal text-slate-100 outline-none"
          />
        </label>
        <label className="text-[10px] uppercase tracking-[0.16em] text-slate-400">
          Take Profit
          <input
            type="number"
            min="0"
            step="any"
            value={takeProfit}
            onChange={(event) => setTakeProfit(event.target.value)}
            placeholder="Optional"
            className="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-900/60 px-3 py-2 text-sm normal-case tracking-normal text-slate-100 outline-none"
          />
        </label>
      </div>
      <div className="mt-1 text-[9px] text-slate-500">Bracket levels are applied to buy orders.</div>

      <div className="mt-3 grid grid-cols-2 gap-2">
        <button
          disabled={busy || !price}
          onClick={() => send('BUY')}
          className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs font-semibold uppercase tracking-[0.2em] text-emerald-200 transition hover:bg-emerald-500/20 disabled:opacity-50"
        >
          Buy
        </button>
        <button
          disabled={busy || !price}
          onClick={() => send('SELL')}
          className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs font-semibold uppercase tracking-[0.2em] text-rose-200 transition hover:bg-rose-500/20 disabled:opacity-50"
        >
          Sell
        </button>
      </div>

      <button onClick={reset} className="mt-3 text-[10px] uppercase tracking-[0.2em] text-slate-500 hover:text-slate-300">
        Reset account
      </button>
    </div>
  );
}
