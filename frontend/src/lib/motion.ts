import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';

/**
 * Central motion system.
 *
 * One place registers GSAP plugins, defines the easing/duration language and
 * exposes small, reusable animation helpers. Every consumer is expected to
 * clean up its own gsap.context()/ScrollTrigger instances on unmount.
 */

let registered = false;

export function ensureGsap(): void {
  if (registered || typeof window === 'undefined') return;
  gsap.registerPlugin(ScrollTrigger);
  registered = true;
}

export const MOTION = {
  /** Signature ease — smooth, decisive, never bouncy. */
  ease: 'power3.out',
  easeSoft: 'power2.out',
  easeInOut: 'power2.inOut',
  dur: {
    fast: 0.28,
    base: 0.52,
    slow: 0.78,
  },
  stagger: 0.055,
} as const;

export function prefersReducedMotion(): boolean {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return false;
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

export function onReducedMotionChange(handler: (reduced: boolean) => void): () => void {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return () => {};
  const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
  const listener = (event: MediaQueryListEvent) => handler(event.matches);
  mq.addEventListener('change', listener);
  return () => mq.removeEventListener('change', listener);
}

/** Fade + rise used by page transitions and section reveals. */
export function fadeRise(
  target: gsap.TweenTarget,
  vars: gsap.TweenVars = {},
): gsap.core.Tween {
  return gsap.fromTo(
    target,
    { opacity: 0, y: 14 },
    { opacity: 1, y: 0, duration: MOTION.dur.base, ease: MOTION.ease, ...vars },
  );
}

/** Staggered entrance for a group of elements, cleaned up by the caller. */
export function staggerReveal(
  targets: gsap.TweenTarget,
  vars: gsap.TweenVars = {},
): gsap.core.Tween {
  return gsap.fromTo(
    targets,
    { opacity: 0, y: 12 },
    {
      opacity: 1,
      y: 0,
      duration: MOTION.dur.base,
      ease: MOTION.ease,
      stagger: MOTION.stagger,
      ...vars,
    },
  );
}

export { gsap, ScrollTrigger };
