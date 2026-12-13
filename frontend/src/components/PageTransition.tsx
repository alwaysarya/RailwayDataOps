import { useEffect, useRef, type ReactNode } from 'react';
import { ensureGsap, gsap, MOTION, prefersReducedMotion } from '../lib/motion';

/**
 * Page-level entrance. Keeps navigation feeling instant while giving the new
 * page a short, confident settle. Section-level choreography is owned by
 * <Reveal /> so the two never fight over the same elements.
 */
export function PageTransition({ children, pageKey }: { children: ReactNode; pageKey: string }) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el || prefersReducedMotion()) return;
    ensureGsap();

    const ctx = gsap.context(() => {
      gsap.fromTo(
        el,
        { opacity: 0, y: 7 },
        { opacity: 1, y: 0, duration: MOTION.dur.fast, ease: MOTION.ease, clearProps: 'transform' },
      );
      const head = el.querySelectorAll('.page-head > *');
      if (head.length) {
        gsap.fromTo(
          head,
          { y: 10, opacity: 0 },
          { y: 0, opacity: 1, duration: MOTION.dur.base, ease: MOTION.ease, stagger: MOTION.stagger },
        );
      }

      const hero = el.querySelector('.hero');
      if (hero) {
        gsap.fromTo(
          hero,
          { y: 14, scale: 0.994, opacity: 0 },
          { y: 0, scale: 1, opacity: 1, duration: MOTION.dur.slow, delay: 0.04, ease: MOTION.ease, clearProps: 'transform' },
        );
      }

      const sectionHeads = el.querySelectorAll('.page > .section-head');
      if (sectionHeads.length) {
        gsap.fromTo(
          sectionHeads,
          { y: 7, opacity: 0 },
          { y: 0, opacity: 1, duration: MOTION.dur.fast, delay: 0.06, stagger: MOTION.stagger, ease: MOTION.easeSoft },
        );
      }
    }, el);

    return () => ctx.revert();
  }, [pageKey]);

  return <div ref={ref}>{children}</div>;
}
