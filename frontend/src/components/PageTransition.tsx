import { useEffect, useRef, type ReactNode } from 'react';
import { ensureGsap, gsap, prefersReducedMotion } from '../lib/motion';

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
        { opacity: 1, y: 0, duration: 0.38, ease: 'power3.out', clearProps: 'transform' },
      );
      const head = el.querySelectorAll('.page-head > *');
      if (head.length) {
        gsap.fromTo(
          head,
          { y: 12, opacity: 0 },
          { y: 0, opacity: 1, duration: 0.6, ease: 'power3.out', stagger: 0.06 },
        );
      }

      const hero = el.querySelector('.hero');
      if (hero) {
        gsap.fromTo(
          hero,
          { y: 16, scale: 0.992, opacity: 0 },
          { y: 0, scale: 1, opacity: 1, duration: 0.72, delay: 0.04, ease: 'power3.out', clearProps: 'transform' },
        );
      }

      const sectionHeads = el.querySelectorAll('.page > .section-head');
      if (sectionHeads.length) {
        gsap.fromTo(
          sectionHeads,
          { y: 8, opacity: 0 },
          { y: 0, opacity: 1, duration: 0.42, delay: 0.08, stagger: 0.045, ease: 'power2.out' },
        );
      }
    }, el);

    return () => ctx.revert();
  }, [pageKey]);

  return <div ref={ref}>{children}</div>;
}
