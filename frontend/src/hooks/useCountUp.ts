import { useEffect, useRef, useState } from 'react';

export function useCountUp(target: number, duration = 1100, start = true) {
  const [value, setValue] = useState(0);
  const raf = useRef<number | null>(null);
  const current = useRef(0);

  useEffect(() => {
    if (!start) return;
    const to = Number.isFinite(target) ? target : 0;
    const motionQuery = typeof window !== 'undefined' && typeof window.matchMedia === 'function'
      ? window.matchMedia('(prefers-reduced-motion: reduce)')
      : null;
    let active = true;

    const finish = () => {
      if (raf.current != null) cancelAnimationFrame(raf.current);
      raf.current = null;
      current.current = to;
      setValue(to);
    };

    if (motionQuery?.matches || duration <= 0 || current.current === to) {
      finish();
    } else {
      const from = current.current;
      const t0 = performance.now();
      const tick = (now: number) => {
        if (!active) return;
        const p = Math.min(1, (now - t0) / duration);
        const eased = 1 - Math.pow(1 - p, 3);
        const next = from + (to - from) * eased;
        current.current = next;
        setValue(next);
        if (p < 1) raf.current = requestAnimationFrame(tick);
        else raf.current = null;
      };
      raf.current = requestAnimationFrame(tick);
    }

    const onMotionChange = (event: MediaQueryListEvent) => {
      if (event.matches) finish();
    };
    motionQuery?.addEventListener('change', onMotionChange);
    return () => {
      active = false;
      motionQuery?.removeEventListener('change', onMotionChange);
      if (raf.current != null) cancelAnimationFrame(raf.current);
      raf.current = null;
    };
  }, [target, duration, start]);

  return value;
}
