import { useEffect, useRef, useState } from 'react';

export function useCountUp(target: number, duration = 1100, start = true) {
  const [value, setValue] = useState(0);
  const raf = useRef<number | null>(null);
  const current = useRef(0);

  useEffect(() => {
    if (!start) return;
    const to = Number.isFinite(target) ? target : 0;
    const reduceMotion =
      typeof window !== 'undefined' &&
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    if (reduceMotion || duration <= 0 || current.current === to) {
      current.current = to;
      setValue(to);
      return;
    }

    const from = current.current;
    const t0 = performance.now();
    const tick = (now: number) => {
      const p = Math.min(1, (now - t0) / duration);
      const eased = 1 - Math.pow(1 - p, 3);
      const next = from + (to - from) * eased;
      current.current = next;
      setValue(next);
      if (p < 1) raf.current = requestAnimationFrame(tick);
    };
    raf.current = requestAnimationFrame(tick);
    return () => {
      if (raf.current) cancelAnimationFrame(raf.current);
    };
  }, [target, duration, start]);

  return value;
}
