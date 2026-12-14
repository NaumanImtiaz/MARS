import { motion } from 'framer-motion';

const stars = Array.from({ length: 42 }, (_, index) => ({
  id: index,
  left: `${(index * 17) % 100}%`,
  top: `${(index * 23) % 100}%`,
  size: `${2 + ((index * 7) % 6)}px`,
  delay: (index % 9) * 0.35,
  opacity: 0.25 + (index % 5) * 0.12,
}));

export default function SpaceBackground() {
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden">
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_top,_rgba(38,166,154,0.18),_transparent_22%),radial-gradient(circle_at_bottom_right,_rgba(59,130,246,0.12),_transparent_28%),linear-gradient(180deg,_#0a0f17_0%,_#131722_100%)]" />
      <div className="absolute inset-0 opacity-60 [background-image:linear-gradient(rgba(148,163,184,0.04)_1px,transparent_1px),linear-gradient(90deg,rgba(148,163,184,0.04)_1px,transparent_1px)] [background-size:30px_30px]" />

      {stars.map((star) => (
        <motion.span
          key={star.id}
          className="absolute rounded-full bg-white/80"
          style={{
            left: star.left,
            top: star.top,
            width: star.size,
            height: star.size,
            opacity: star.opacity,
          }}
          animate={{ opacity: [star.opacity, star.opacity + 0.3, star.opacity] }}
          transition={{ duration: 2.6, repeat: Infinity, delay: star.delay }}
        />
      ))}

      <motion.div
        className="absolute left-[14%] top-[18%] h-52 w-52 rounded-full border border-cyan-400/20 bg-cyan-500/5 blur-3xl"
        animate={{ scale: [1, 1.18, 1], opacity: [0.4, 0.8, 0.4] }}
        transition={{ duration: 7, repeat: Infinity }}
      />
      <motion.div
        className="absolute bottom-[12%] right-[14%] h-56 w-56 rounded-full border border-teal-400/20 bg-teal-500/5 blur-3xl"
        animate={{ scale: [1.05, 1.25, 1.05], opacity: [0.45, 0.9, 0.45] }}
        transition={{ duration: 8, repeat: Infinity }}
      />

      <div className="absolute right-8 top-8 flex items-center gap-3 rounded-full border border-cyan-400/20 bg-slate-900/40 px-3 py-2 text-[10px] font-semibold uppercase tracking-[0.35em] text-cyan-200 backdrop-blur-md">
        <span className="h-2 w-2 rounded-full bg-cyan-400 shadow-[0_0_14px_rgba(34,211,238,0.9)]" />
        ORBITAL LINK
      </div>
    </div>
  );
}
