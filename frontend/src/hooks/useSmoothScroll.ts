import { useEffect } from 'react';
import Lenis from 'lenis';
import { ensureGsap, gsap, ScrollTrigger, prefersReducedMotion } from '../lib/motion';

/**
 * Window-level smooth scrolling shared by the whole app.
 *
 * Lenis only owns the document scroll. Nested scrollers (sidebar nav, modal
 * bodies, command-palette results, table panes) are marked with
 * `data-lenis-prevent` so they keep native scrolling. When the user asks for
 * reduced motion we never create a Lenis instance at all.
 */

let instance: Lenis | null = null;

export function scrollToTop(immediate = false): void {
  if (instance) {
    instance.scrollTo(0, { immediate });
    return;
  }
  if (typeof window !== 'undefined') {
    window.scrollTo({ top: 0, behavior: immediate ? 'auto' : 'smooth' });
  }
}

export function getLenis(): Lenis | null {
  return instance;
}

export function useSmoothScroll(enabled = true): void {
  useEffect(() => {
    if (!enabled || typeof window === 'undefined') return;
    if (prefersReducedMotion()) return;

    ensureGsap();
    const lenis = new Lenis({
      duration: 1.05,
      easing: (t) => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
      smoothWheel: true,
      wheelMultiplier: 1,
      touchMultiplier: 1.35,
      autoRaf: false,
    });
    instance = lenis;

    const update = (time: number) => lenis.raf(time * 1000);
    lenis.on('scroll', ScrollTrigger.update);
    gsap.ticker.add(update);
    gsap.ticker.lagSmoothing(0);
    ScrollTrigger.refresh();

    return () => {
      gsap.ticker.remove(update);
      lenis.destroy();
      instance = null;
    };
  }, [enabled]);
}
