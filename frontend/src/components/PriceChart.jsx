import { useEffect, useRef, useState } from 'react';
import { createChart, CandlestickSeries, ColorType } from 'lightweight-charts';
import { Activity, BarChart3, Gauge, TrendingUp } from 'lucide-react';

const timeframeOptions = ['1m', '15m', '1h', '4h', '1D'];
const indicatorOptions = ['RSI', 'MACD', 'VWAP', 'BOLL'];

export default function PriceChart({
  chartHistory,
  activeSymbol,
  latestPrice,
  brokerMode,
  marketDataError,
  selectedTimeframe,
  selectedIndicator,
  activePosition,
  onTimeframeChange,
  onIndicatorChange,
}) {
  const chartContainerRef = useRef(null);
  const chartRef = useRef(null);
  const seriesRef = useRef(null);
  const priceLinesRef = useRef([]);
  const [seriesName, setSeriesName] = useState('AAPL');
  const lastViewKey = useRef('');

  useEffect(() => {
    if (!chartContainerRef.current) return;

    const chart = createChart(chartContainerRef.current, {
      layout: {
        background: { type: ColorType.Solid, color: '#101722' },
        textColor: '#cbd5e1',
        fontFamily: 'Inter, sans-serif',
      },
      grid: {
        vertLines: { color: 'rgba(148, 163, 184, 0.08)' },
        horzLines: { color: 'rgba(148, 163, 184, 0.08)' },
      },
      crosshair: {
        mode: 1,
      },
      rightPriceScale: {
        borderColor: 'rgba(148, 163, 184, 0.2)',
      },
      timeScale: {
        borderColor: 'rgba(148, 163, 184, 0.2)',
        timeVisible: true,
        secondsVisible: false,
      },
      width: chartContainerRef.current.clientWidth,
      height: 360,
    });

    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: '#26a69a',
      downColor: '#ef5350',
      wickUpColor: '#26a69a',
      wickDownColor: '#ef5350',
      borderVisible: false,
      priceLineVisible: false,
      lastValueVisible: true,
    });

    chartRef.current = chart;
    seriesRef.current = candleSeries;

    const handleResize = () => {
      chart.applyOptions({ width: chartContainerRef.current.clientWidth });
    };

    window.addEventListener('resize', handleResize);

    return () => {
      window.removeEventListener('resize', handleResize);
      chart.remove();
    };
  }, []);

  useEffect(() => {
    const series = seriesRef.current;
    if (!series) return undefined;

    priceLinesRef.current.forEach((line) => series.removePriceLine(line));
    priceLinesRef.current = [];

    if (Number(activePosition?.stop_loss) > 0) {
      priceLinesRef.current.push(series.createPriceLine({
        price: Number(activePosition.stop_loss),
        color: '#fb7185',
        lineWidth: 2,
        lineStyle: 2,
        axisLabelVisible: true,
        title: 'SL',
      }));
    }
    if (Number(activePosition?.take_profit) > 0) {
      priceLinesRef.current.push(series.createPriceLine({
        price: Number(activePosition.take_profit),
        color: '#34d399',
        lineWidth: 2,
        lineStyle: 2,
        axisLabelVisible: true,
        title: 'TP',
      }));
    }

    return () => {
      priceLinesRef.current.forEach((line) => series.removePriceLine(line));
      priceLinesRef.current = [];
    };
  }, [activePosition?.stop_loss, activePosition?.take_profit]);

  useEffect(() => {
    const series = seriesRef.current;
    if (!series) return;

    const symbol = activeSymbol || 'AAPL';
    setSeriesName(symbol);

    const history = Array.isArray(chartHistory) ? chartHistory : [];
    if (history.length > 0) {
      const normalized = history.map((point) => {
        if (point.open !== undefined && point.high !== undefined && point.low !== undefined && point.close !== undefined) {
          return {
            time: typeof point.time === 'number' ? point.time : Math.floor(new Date(point.time).getTime() / 1000),
            open: Number(point.open),
            high: Number(point.high),
            low: Number(point.low),
            close: Number(point.close),
          };
        }

        return {
          time: typeof point.time === 'number' ? point.time : Math.floor(new Date(point.time).getTime() / 1000),
          open: Number(point.price),
          high: Number(point.price),
          low: Number(point.price),
          close: Number(point.price),
        };
      }).filter((point) => Number.isFinite(point.time)
        && Number.isFinite(point.open)
        && Number.isFinite(point.high)
        && Number.isFinite(point.low)
        && Number.isFinite(point.close));

      series.setData(normalized);
    } else {
      series.setData([]);
    }

    const viewKey = `${symbol}-${selectedTimeframe}`;
    if (chartRef.current && lastViewKey.current !== viewKey && history.length > 0) {
      chartRef.current.timeScale().fitContent();
      lastViewKey.current = viewKey;
    }
  }, [chartHistory, activeSymbol, selectedTimeframe]);

  useEffect(() => {
    const series = seriesRef.current;
    const history = Array.isArray(chartHistory) ? chartHistory : [];
    if (!series || !history.length || !Number.isFinite(Number(latestPrice)) || Number(latestPrice) <= 0) return;

    const latest = history[history.length - 1];
    const time = typeof latest.time === 'number'
      ? latest.time
      : Math.floor(new Date(latest.time).getTime() / 1000);
    if (!Number.isFinite(time)) return;
    const price = Number(latestPrice);
    series.update({
      time,
      open: Number(latest.open ?? latest.price ?? price),
      high: Math.max(Number(latest.high ?? price), price),
      low: Math.min(Number(latest.low ?? price), price),
      close: price,
    });
  }, [chartHistory, latestPrice]);

  const candlesAvailable = Array.isArray(chartHistory) && chartHistory.length > 0;
  const modeLabel = brokerMode === 'alpaca_live' ? 'Alpaca Live' : brokerMode === 'alpaca_paper' ? 'Alpaca Paper' : 'Virtual';

  return (
    <div className="glass-panel flex h-full flex-col rounded-2xl border border-[#2a2e39] p-4 shadow-panel">
      <div className="mb-3 flex items-center justify-between gap-3 border-b border-[#2a2e39] pb-3">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-cyan-500/30 bg-cyan-500/10 text-cyan-300">
            <BarChart3 className="h-4 w-4" />
          </div>
          <div>
            <div className="text-[10px] uppercase tracking-[0.3em] text-slate-400">{modeLabel} Market Data</div>
            <div className="mt-1 text-xl font-bold text-cyan-300">{seriesName}</div>
          </div>
        </div>
        {marketDataError ? (
          <div
            role="alert"
            title={marketDataError}
            className="max-w-[45%] text-right text-[10px] font-semibold text-rose-300"
          >
            DATA ERROR · {marketDataError}
          </div>
        ) : (
          <div className="flex items-center gap-2 text-xs uppercase tracking-[0.2em] text-slate-300">
            <span className="flex h-2.5 w-2.5 items-center justify-center rounded-full bg-emerald-400 shadow-[0_0_12px_rgba(16,185,129,0.95)]" />
            {brokerMode.startsWith('alpaca_') ? 'polling' : 'streaming'}
          </div>
        )}
      </div>

      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          {timeframeOptions.map((timeframe) => (
            <button
              key={timeframe}
              onClick={() => onTimeframeChange?.(timeframe)}
              className={`rounded-md border px-2.5 py-1.5 text-[10px] font-semibold uppercase tracking-[0.2em] transition ${
                selectedTimeframe === timeframe
                  ? 'border-cyan-500/50 bg-cyan-500/10 text-cyan-200'
                  : 'border-[#2a2e39] bg-[#131722]/80 text-slate-400 hover:text-slate-200'
              }`}
            >
              {timeframe}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {indicatorOptions.map((indicator) => (
            <button
              key={indicator}
              onClick={() => onIndicatorChange?.(indicator)}
              className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1.5 text-[10px] font-semibold uppercase tracking-[0.2em] transition ${
                selectedIndicator === indicator
                  ? 'border-teal-500/50 bg-teal-500/10 text-teal-200'
                  : 'border-[#2a2e39] bg-[#131722]/80 text-slate-400 hover:text-slate-200'
              }`}
            >
              <Gauge className="h-3 w-3" />
              {indicator}
            </button>
          ))}
        </div>
      </div>

      <div className="mb-3 flex items-center justify-between rounded-xl border border-[#2a2e39] bg-[#131722]/80 px-3 py-2 text-[10px] uppercase tracking-[0.2em] text-slate-400">
        <div className="flex items-center gap-2">
          <Activity className="h-3.5 w-3.5 text-emerald-400" />
          <span>Signal</span>
        </div>
        <div className="flex items-center gap-2 text-emerald-400">
          <TrendingUp className="h-3.5 w-3.5" />
          {selectedTimeframe} · {selectedIndicator}
        </div>
      </div>

      <div className="relative">
        <div ref={chartContainerRef} className="h-[360px] w-full rounded-xl border border-[#2a2e39] bg-[#0d111b]/80" />
        {!candlesAvailable && (
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center px-6 text-center text-xs text-slate-400">
            {marketDataError || 'Waiting for market bars...'}
          </div>
        )}
      </div>
    </div>
  );
}
