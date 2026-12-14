import { useEffect, useMemo, useState } from 'react';
import { Command } from 'cmdk';
import { AnimatePresence, motion } from 'framer-motion';
import { Search, ArrowUpRight, CandlestickChart, Orbit, Radar, Sparkles } from 'lucide-react';

export default function CommandPalette({ open, onOpenChange, actions }) {
  const [query, setQuery] = useState('');

  useEffect(() => {
    if (!open) setQuery('');
  }, [open]);

  const filteredActions = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    if (!normalized) return actions;

    return actions.filter((action) => {
      const haystack = [action.label, action.description, ...(action.keywords || [])].join(' ').toLowerCase();
      return haystack.includes(normalized);
    });
  }, [actions, query]);

  return (
    <AnimatePresence>
      {open ? (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-50 flex items-start justify-center bg-slate-950/70 p-4 pt-20 backdrop-blur-sm"
          onClick={() => onOpenChange(false)}
        >
          <motion.div
            initial={{ y: -12, scale: 0.98, opacity: 0 }}
            animate={{ y: 0, scale: 1, opacity: 1 }}
            exit={{ y: -8, scale: 0.98, opacity: 0 }}
            transition={{ duration: 0.18 }}
            className="w-full max-w-2xl overflow-hidden rounded-2xl border border-[#2a2e39] bg-[#1e222d]/95 shadow-[0_30px_80px_rgba(7,10,20,0.8)]"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="flex items-center gap-3 border-b border-[#2a2e39] bg-[#131722]/90 px-4 py-3">
              <Search className="h-4 w-4 text-cyan-300" />
              <Command value={query} onValueChange={(value) => {
                const action = actions.find((item) => item.id === value);
                if (action) {
                  action.onSelect();
                  onOpenChange(false);
                }
              }} label="Global Command Menu" className="w-full">
                <Command.Input
                  value={query}
                  onValueChange={setQuery}
                  placeholder="Search tickers, views, or actions..."
                  className="w-full border-0 bg-transparent text-sm text-slate-100 outline-none placeholder:text-slate-500"
                />
              </Command>
            </div>

            <div className="max-h-[420px] overflow-y-auto p-2">
              <Command.List>
                <Command.Empty className="px-3 py-10 text-center text-sm text-slate-400">
                  No matching actions.
                </Command.Empty>

                <div className="space-y-2 pb-2">
                  <div className="px-3 pt-2 text-[10px] font-medium uppercase tracking-[0.28em] text-slate-500">
                    Quick actions
                  </div>
                  {filteredActions.map((action) => (
                    <Command.Item
                      key={action.id}
                      value={action.id}
                      className="flex cursor-pointer items-center justify-between rounded-xl border border-transparent px-3 py-2.5 text-left text-slate-100 transition hover:border-cyan-500/30 hover:bg-slate-800/80 data-[selected=true]:border-cyan-500/40 data-[selected=true]:bg-slate-800/90"
                    >
                      <div className="flex items-center gap-3">
                        <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-cyan-500/20 bg-cyan-500/5 text-cyan-300">
                          {action.icon === 'ticker' && <CandlestickChart className="h-4 w-4" />}
                          {action.icon === 'view' && <Orbit className="h-4 w-4" />}
                          {action.icon === 'indicator' && <Radar className="h-4 w-4" />}
                          {action.icon === 'signal' && <Sparkles className="h-4 w-4" />}
                        </div>
                        <div>
                          <div className="text-sm font-medium">{action.label}</div>
                          <div className="text-xs text-slate-400">{action.description}</div>
                        </div>
                      </div>
                      <ArrowUpRight className="h-4 w-4 text-slate-500" />
                    </Command.Item>
                  ))}
                </div>
              </Command.List>
            </div>
          </motion.div>
        </motion.div>
      ) : null}
    </AnimatePresence>
  );
}
