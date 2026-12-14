import { useEffect, useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import { Activity, ArrowUpRight, Command, Gauge, MoonStar, Sparkles } from 'lucide-react';
import { Toaster, toast } from 'sonner';
import Header from './components/Header';
import PriceChart from './components/PriceChart';
import AgentChatFeed from './components/AgentChatFeed';
import OrderBook from './components/OrderBook';
import NewsAIInsights from './components/NewsAIInsights';
import AgentDebate from './components/AgentDebate';
import CommandPalette from './components/CommandPalette';
import SpaceBackground from './components/SpaceBackground';
import TradeTicket from './components/TradeTicket';
import AuthScreen from './components/AuthScreen';
import BrokerSettings from './components/BrokerSettings';
import { API_URL, apiFetch, getSession, signOut } from './lib/supabase';

const API = API_URL;

export default function App() {
  const [session, setSession] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);

  useEffect(() => {
    getSession()
      .then(setSession)
      .catch(() => setSession(null))
      .finally(() => setAuthLoading(false));
  }, []);

  const handleSignOut = async () => {
    try {
      await signOut();
    } catch (error) {
      toast.error(error.message || 'Unable to contact Supabase sign-out.');
    } finally {
      setSession(null);
    }
  };

  if (authLoading) {
    return <div className="flex min-h-screen items-center justify-center bg-[#131722] text-sm text-slate-400">Loading TREX session...</div>;
  }
  if (!session) return <AuthScreen onAuthenticated={setSession} />;

  return <TradingTerminal session={session} onSignOut={handleSignOut} />;
}

function TradingTerminal({ session, onSignOut }) {
  const [socketStatus, setSocketStatus] = useState('CONNECTING');
  const [snapshot, setSnapshot] = useState(null);
  const [activeSymbol, setActiveSymbol] = useState('AAPL');
  const [selectedTimeframe, setSelectedTimeframe] = useState('1h');
  const [selectedIndicator, setSelectedIndicator] = useState('RSI');
  const [chartHistory, setChartHistory] = useState({});
  const [chartDataError, setChartDataError] = useState('');
  const [marketDataError, setMarketDataError] = useState('');
  const [commandPaletteOpen, setCommandPaletteOpen] = useState(false);
  const [account, setAccount] = useState(null);
  const [brokerMode, setBrokerMode] = useState('virtual');
  const [tradeHistory, setTradeHistory] = useState([]);
  const [tradeHistoryError, setTradeHistoryError] = useState('');
  const [tradeHistoryVersion, setTradeHistoryVersion] = useState(0);
  const [newsInput, setNewsInput] = useState('Fed signals larger rate-cut path as inflation cools below expectations');
  const [customNewsResult, setCustomNewsResult] = useState(null);
  const [isAnalyzing, setIsAnalyzing] = useState(false);

  const handleAnalyzeNews = async () => {
    if (!newsInput.trim()) return;

    setIsAnalyzing(true);
    try {
      const response = await apiFetch(`${API}/api/news/analyze`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ headline: newsInput, symbols: ['AAPL', 'TSLA', 'BTC'] }),
      });

      const payload = await response.json();
      setCustomNewsResult(payload);
    } catch (error) {
      setCustomNewsResult({
        direction: 'HOLD',
        confidence: 0,
        expected_move_pct: 0,
        rationale: 'Unable to analyze the news source right now.',
        headline: newsInput,
      });
    } finally {
      setIsAnalyzing(false);
    }
  };

  useEffect(() => {
    let socket;
    let retry;
    let closed = false;

    let expiryTimer;
    const connect = async () => {
      let token;
      let activeSession;
      try {
        activeSession = await getSession();
        token = activeSession?.access_token;
      } catch {
        setSocketStatus('OFFLINE');
        if (!closed) retry = setTimeout(connect, 2000);
        return;
      }
      if (closed) return;
      const socketUrl = new URL(`${API.replace(/^http/, 'ws')}/ws`);
      if (token) socketUrl.searchParams.set('token', token);
      socket = new WebSocket(socketUrl);
      socket.onopen = () => setSocketStatus('LIVE');
      socket.onclose = () => {
        clearTimeout(expiryTimer);
        setSocketStatus('OFFLINE');
        if (!closed) retry = setTimeout(connect, 2000);
      };
      socket.onerror = () => socket.close();
      socket.onmessage = (event) => {
        const payload = JSON.parse(event.data);
        setSnapshot(payload);
        if (payload.account) setAccount(payload.account);
        setMarketDataError(payload.market_data_error || '');
      };
      if (activeSession?.expires_at) {
        const refreshIn = Math.max(1000, (activeSession.expires_at - Math.floor(Date.now() / 1000) - 60) * 1000);
        expiryTimer = setTimeout(() => socket?.close(), refreshIn);
      }
    };

    connect();
    return () => {
      closed = true;
      clearTimeout(retry);
      clearTimeout(expiryTimer);
      if (socket) {
        socket.onclose = null;
        socket.close();
      }
    };
  }, [session.access_token, session.expires_at]);

  const marketStats = useMemo(() => {
    const current = snapshot?.tickers || [];
    const avgMove = current.length ? current.reduce((s, t) => s + t.change_pct, 0) / current.length : 0;
    const a = account;
    const money = (v) => `$${Math.round(v ?? 0).toLocaleString()}`;
    return [
      { label: 'Mkt Avg', value: `${avgMove.toFixed(2)}%`, positive: avgMove >= 0 },
      { label: 'Cash', value: money(a?.cash), positive: true },
      { label: 'Buying Power', value: money(a?.buying_power ?? a?.cash), positive: true },
      { label: 'Invested', value: money((a?.equity ?? 0) - (a?.cash ?? 0)), positive: false },
      { label: 'Realized', value: money(a?.realized_pnl), positive: (a?.realized_pnl ?? 0) >= 0 },
      { label: 'Return', value: `${(a?.return_pct ?? 0).toFixed(2)}%`, positive: (a?.return_pct ?? 0) >= 0 },
      {
        label: 'Data',
        value: marketDataError ? 'ERROR' : brokerMode.startsWith('alpaca_') ? 'ALPACA' : snapshot?.source?.startsWith('LIVE') ? 'LIVE' : snapshot ? 'SIM' : '...',
        positive: !marketDataError && (brokerMode.startsWith('alpaca_') || snapshot?.source === 'LIVE'),
      },
    ];
  }, [snapshot, account, marketDataError, brokerMode]);

  const positions = account?.positions || [];
  const pnl = account?.total_pnl ?? 0;
  const accountBalance = Math.round(account?.equity ?? 0);
  const activePosition = positions.find((position) => position.symbol === activeSymbol);

  useEffect(() => {
    const controller = new AbortController();
    apiFetch(`${API}/api/history?view=trades&limit=100`, { signal: controller.signal })
      .then(async (response) => {
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.detail || 'Unable to load trade history.');
        setTradeHistory(payload.trades || []);
        setTradeHistoryError('');
      })
      .catch((error) => {
        if (error.name !== 'AbortError') setTradeHistoryError(error.message || 'Unable to load trade history.');
      });
    return () => controller.abort();
  }, [brokerMode, tradeHistoryVersion, session.access_token]);

  useEffect(() => {
    let active = true;
    let controller;
    setMarketDataError('');

    const refreshMarket = async () => {
      if (document.visibilityState === 'hidden') return;
      controller?.abort();
      controller = new AbortController();
      try {
        const response = await apiFetch(`${API}/api/market/snapshot`, { signal: controller.signal });
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.detail || 'Unable to refresh broker market data.');
        if (!active) return;
        setSnapshot(payload);
        if (payload.account) setAccount(payload.account);
        setMarketDataError(payload.market_data_error || '');
      } catch (error) {
        if (active && error.name !== 'AbortError') {
          setMarketDataError(error.message || 'Unable to refresh broker market data.');
        }
      }
    };

    refreshMarket();
    const interval = setInterval(refreshMarket, 4000);
    return () => {
      active = false;
      clearInterval(interval);
      controller?.abort();
    };
  }, [activeSymbol, brokerMode, session.access_token]);

  const executeSignal = async () => {
    if (!customNewsResult) return;
    try {
      const res = await apiFetch(`${API}/api/order/signal`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ symbol: activeSymbol, direction: customNewsResult.direction, confidence: customNewsResult.confidence, note: customNewsResult.headline }),
      });
      const data = await res.json();
      if (data.executed) {
        setAccount(data.account);
        setTradeHistoryVersion((version) => version + 1);
        toast.success(`${data.order.side} ${data.order.qty} ${data.order.symbol} @ ${data.order.price}`);
      } else {
        toast.warning(data.reason || 'No trade placed');
      }
    } catch {
      toast.error('Backend unreachable');
    }
  };

  const activeTicker = snapshot?.tickers?.find((item) => item.symbol === activeSymbol) || {
    symbol: activeSymbol,
    price: activePosition?.current_price ?? activePosition?.price ?? null,
    change_pct: 0,
  };

  const activePrice = activeTicker.price ?? null;
  const activeTrend = activeTicker.change_pct >= 0 ? 'Bullish' : 'Bearish';

  const commandActions = useMemo(
    () => [
      { id: 'ticker-aapl', label: 'AAPL', description: 'Jump to Apple', keywords: ['apple', 'equity', 'stock'], icon: 'ticker', onSelect: () => setActiveSymbol('AAPL') },
      { id: 'ticker-tsla', label: 'TSLA', description: 'Jump to Tesla', keywords: ['tesla', 'ev', 'auto'], icon: 'ticker', onSelect: () => setActiveSymbol('TSLA') },
      { id: 'ticker-btc', label: 'BTC', description: 'Jump to Bitcoin', keywords: ['bitcoin', 'crypto', 'btc'], icon: 'ticker', onSelect: () => setActiveSymbol('BTC') },
      { id: 'tf-1m', label: '1m', description: 'Switch 1m timeframe', keywords: ['timeframe', 'chart', '1m'], icon: 'view', onSelect: () => setSelectedTimeframe('1m') },
      { id: 'tf-15m', label: '15m', description: 'Switch 15m timeframe', keywords: ['timeframe', 'chart', '15m'], icon: 'view', onSelect: () => setSelectedTimeframe('15m') },
      { id: 'tf-1h', label: '1h', description: 'Switch 1h timeframe', keywords: ['timeframe', 'chart', '1h'], icon: 'view', onSelect: () => setSelectedTimeframe('1h') },
      { id: 'tf-4h', label: '4h', description: 'Switch 4h timeframe', keywords: ['timeframe', 'chart', '4h'], icon: 'view', onSelect: () => setSelectedTimeframe('4h') },
      { id: 'tf-1d', label: '1D', description: 'Switch daily timeframe', keywords: ['timeframe', 'chart', '1d'], icon: 'view', onSelect: () => setSelectedTimeframe('1D') },
      { id: 'indicator-rsi', label: 'RSI', description: 'Toggle RSI overlay', keywords: ['indicator', 'rsi', 'oscillator'], icon: 'indicator', onSelect: () => { setSelectedIndicator('RSI'); toast.success('RSI overlay enabled'); } },
      { id: 'indicator-macd', label: 'MACD', description: 'Toggle MACD overlay', keywords: ['indicator', 'macd', 'momentum'], icon: 'indicator', onSelect: () => { setSelectedIndicator('MACD'); toast.success('MACD overlay enabled'); } },
      { id: 'signal-brief', label: 'AI signal brief', description: 'Open the latest signal summary', keywords: ['signal', 'ai', 'brief'], icon: 'signal', onSelect: () => toast.info('AI signal brief refreshed') },
    ],
    []
  );

  useEffect(() => {
    const onKeydown = (event) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setCommandPaletteOpen((value) => !value);
      }
    };

    window.addEventListener('keydown', onKeydown);
    return () => window.removeEventListener('keydown', onKeydown);
  }, []);

  useEffect(() => {
    const symbol = activeSymbol || 'AAPL';
    const timeframe = selectedTimeframe || '1h';
    const cacheKey = `${brokerMode}:${symbol}:${timeframe.toLowerCase()}`;
    const controller = new AbortController();
    let active = true;
    setChartDataError('');
    const refreshBars = async () => {
      if (document.visibilityState === 'hidden') return;
      try {
        const response = await apiFetch(
          `${API}/api/history?symbol=${encodeURIComponent(symbol)}&timeframe=${encodeURIComponent(timeframe)}&points=80`,
          { signal: controller.signal }
        );
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.detail || 'Unable to load market bars.');
        if (!active) return;
        setChartHistory((prev) => ({ ...prev, [cacheKey]: payload.candles || [] }));
        setChartDataError('');
      } catch (error) {
        if (active && error.name !== 'AbortError') {
          setChartHistory((prev) => ({ ...prev, [cacheKey]: [] }));
          setChartDataError(error.message || 'Unable to load market bars.');
        }
      }
    };

    refreshBars();
    const interval = setInterval(refreshBars, 20000);
    return () => {
      active = false;
      clearInterval(interval);
      controller.abort();
    };
  }, [activeSymbol, selectedTimeframe, brokerMode, session.access_token]);

  const activeChartKey = `${brokerMode}:${activeSymbol}:${selectedTimeframe.toLowerCase()}`;
  const chartError = chartDataError || marketDataError;


  return (
    <div className="relative min-h-screen overflow-hidden bg-[#131722] px-4 py-5 text-slate-100">
      <SpaceBackground />
      <div className="relative z-10 mx-auto max-w-[1600px]">
        <Header stats={marketStats} balance={accountBalance} status={socketStatus} mode={brokerMode} />

        <div className="mt-5 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 text-xs text-slate-400">
            <span className="hidden sm:inline">{session.user?.email}</span>
            <button onClick={onSignOut} className="rounded-lg border border-slate-700 px-3 py-2 uppercase tracking-[0.16em] transition hover:border-rose-500/40 hover:text-rose-200">
              Sign out
            </button>
          </div>
          <button
            onClick={() => setCommandPaletteOpen(true)}
            className="inline-flex items-center gap-2 rounded-xl border border-[#2a2e39] bg-[#1e222d]/90 px-3 py-2 text-[10px] font-medium uppercase tracking-[0.28em] text-slate-300 shadow-panel transition hover:border-cyan-500/40 hover:text-cyan-200"
          >
            <Command className="h-3.5 w-3.5" />
            Quick Actions
            <span className="rounded border border-[#2a2e39] bg-[#131722] px-1 py-0.5 text-[9px] text-slate-400">⌘K</span>
          </button>
        </div>

        <CommandPalette open={commandPaletteOpen} onOpenChange={setCommandPaletteOpen} actions={commandActions} />
        <Toaster richColors closeButton position="top-right" theme="dark" />

        <div className="mt-5 grid gap-5 xl:grid-cols-[1.7fr_0.9fr]">
          <div className="space-y-5">
            <div className="glass-panel rounded-2xl border border-slate-700/80 p-4">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  {['AAPL', 'TSLA', 'BTC'].map((symbol) => (
                    <button
                      key={symbol}
                      onClick={() => setActiveSymbol(symbol)}
                      className={`rounded-full border px-3 py-1.5 text-xs font-semibold uppercase tracking-[0.18em] transition ${
                        activeSymbol === symbol
                          ? 'border-cyan-500/50 bg-cyan-500/10 text-cyan-200'
                          : 'border-[#2a2e39] bg-[#131722]/80 text-slate-300 hover:border-slate-600'
                      }`}
                    >
                      {symbol}
                    </button>
                  ))}
                </div>

                <div className="flex items-center gap-6 text-sm">
                  <div>
                    <div className="text-[10px] uppercase tracking-[0.2em] text-slate-400">Last</div>
                    <div className="mt-1 text-lg font-semibold text-slate-100">
                      {activePrice == null ? '—' : `$${Number(activePrice).toLocaleString()}`}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] uppercase tracking-[0.2em] text-slate-400">Trend</div>
                    <div className={`mt-1 text-lg font-semibold ${activeTicker.change_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {activeTrend}
                    </div>
                  </div>
                </div>
              </div>

              <PriceChart
                chartHistory={chartHistory[activeChartKey] || []}
                activeSymbol={activeSymbol}
                latestPrice={activePrice}
                brokerMode={brokerMode}
                marketDataError={chartError}
                selectedTimeframe={selectedTimeframe}
                selectedIndicator={selectedIndicator}
                activePosition={activePosition}
                onTimeframeChange={setSelectedTimeframe}
                onIndicatorChange={setSelectedIndicator}
              />
            </div>

            <div className="grid gap-5 lg:grid-cols-[1.2fr_0.8fr]">
              <div className="h-full min-h-[320px]">
                <AgentDebate />
              </div>
              <div className="h-full min-h-[320px]">
                <OrderBook positions={positions} pnl={pnl} trades={tradeHistory} historyError={tradeHistoryError} />
              </div>
            </div>
          </div>

          <aside className="space-y-5">
            <BrokerSettings onModeChange={setBrokerMode} />

            <TradeTicket
              symbol={activeSymbol}
              price={activePrice}
              account={account}
              apiBase={API}
              brokerMode={brokerMode}
              onAccount={setAccount}
              onOrderPlaced={() => setTradeHistoryVersion((version) => version + 1)}
            />

            <div className="glass-panel rounded-2xl border border-slate-700/80 p-4">
              <div className="text-[10px] uppercase tracking-[0.3em] text-slate-400">Market Snapshot</div>
              <div className="mt-4 space-y-3">
                {(snapshot?.tickers || []).map((ticker) => (
                  <div key={ticker.symbol} className="rounded-xl border border-slate-700/80 bg-slate-900/50 p-3">
                    <div className="flex items-center justify-between">
                      <div className="text-base font-semibold text-slate-100">{ticker.symbol}</div>
                      <div className={`text-sm font-semibold ${ticker.change_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {ticker.change_pct >= 0 ? '+' : ''}{ticker.change_pct.toFixed(2)}%
                      </div>
                    </div>
                    <div className="mt-2 flex items-center justify-between text-sm text-slate-300">
                      <span>${ticker.price.toLocaleString()}</span>
                      <span>{ticker.volume.toLocaleString()} vol</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="glass-panel rounded-2xl border border-slate-700/80 p-4">
              <div className="text-[10px] uppercase tracking-[0.3em] text-slate-400">AI News Predictor</div>
              <div className="mt-3">
                <textarea
                  value={newsInput}
                  onChange={(event) => setNewsInput(event.target.value)}
                  placeholder="Paste a market headline or news update..."
                  className="h-28 w-full resize-none rounded-xl border border-slate-700 bg-slate-900/60 p-3 text-sm text-slate-100 outline-none ring-0 placeholder:text-slate-500"
                />
                <button
                  onClick={handleAnalyzeNews}
                  disabled={isAnalyzing}
                  className="mt-3 w-full rounded-xl border border-cyan-500/40 bg-cyan-500/10 px-3 py-2 text-xs font-semibold uppercase tracking-[0.2em] text-cyan-200 transition hover:bg-cyan-500/20 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {isAnalyzing ? 'Analyzing...' : 'Predict Impact'}
                </button>
              </div>

              {customNewsResult && (
                <div className="mt-4 rounded-xl border border-slate-700/80 bg-slate-900/50 p-3">
                  <div className="mb-2 flex items-center justify-between gap-2">
                    <div className="text-xs uppercase tracking-[0.2em] text-slate-400">Headline</div>
                    <div className={`text-xs font-semibold uppercase tracking-[0.18em] ${customNewsResult.direction === 'BUY' ? 'text-emerald-400' : customNewsResult.direction === 'SELL' ? 'text-rose-400' : 'text-cyan-300'}`}>
                      {customNewsResult.direction}
                    </div>
                  </div>
                  <div className="text-sm leading-relaxed text-slate-100/90">{customNewsResult.headline}</div>
                  <div className="mt-3 flex items-center justify-between text-xs uppercase tracking-[0.14em] text-slate-400">
                    <span>Confidence</span>
                    <span>{customNewsResult.confidence}%</span>
                  </div>
                  <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-800">
                    <div
                      className={`h-full ${customNewsResult.direction === 'BUY' ? 'bg-emerald-400' : customNewsResult.direction === 'SELL' ? 'bg-rose-400' : 'bg-cyan-400'}`}
                      style={{ width: `${Math.min(100, customNewsResult.confidence || 0)}%` }}
                    />
                  </div>
                  <div className="mt-3 text-xs text-slate-300">
                    Expected move: <span className={customNewsResult.expected_move_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}>{customNewsResult.expected_move_pct > 0 ? '+' : ''}{customNewsResult.expected_move_pct}%</span>
                  </div>
                  <div className="mt-2 text-xs leading-relaxed text-slate-300">{customNewsResult.rationale}</div>
                  <button
                    onClick={executeSignal}
                    className="mt-3 w-full rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs font-semibold uppercase tracking-[0.2em] text-emerald-200 transition hover:bg-emerald-500/20"
                  >
                    Execute paper trade on {activeSymbol}
                  </button>
                </div>
              )}
            </div>

            <NewsAIInsights newsEvent={snapshot?.news_event} aiPredictions={snapshot?.ai_predictions || []} />

            <div className="glass-panel rounded-2xl border border-slate-700/80 p-4">
              <div className="text-[10px] uppercase tracking-[0.3em] text-slate-400">Execution Logic</div>
              <div className="mt-4 space-y-3 text-sm text-slate-200">
                <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3">
                  <div className="font-semibold text-emerald-300">Long conviction</div>
                  <div className="mt-1 text-slate-200">Trend continuation models show persistent LIBOR-aligned momentum in equities.</div>
                </div>
                <div className="rounded-lg border border-cyan-500/30 bg-cyan-500/10 p-3">
                  <div className="font-semibold text-cyan-300">Macro hedge</div>
                  <div className="mt-1 text-slate-200">BTC remains intraday volatile; hedge ratio adjusted to protect realized gains.</div>
                </div>
                <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3">
                  <div className="font-semibold text-rose-300">Risk veto</div>
                  <div className="mt-1 text-slate-200">Chief risk officer can override if momentum exceeds acceptable drawdown thresholds.</div>
                </div>
              </div>
            </div>
          </aside>
        </div>
      </div>
    </div>
  );
}
