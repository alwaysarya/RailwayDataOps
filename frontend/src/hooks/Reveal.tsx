import { useEffect, useRef, type ReactNode } from 'react';
import { ensureGsap, gsap, MOTION, prefersReducedMotion } from '../lib/motion';

/**
 * Scroll-triggered entrance for a section.
 *
 * Uses GSAP + ScrollTrigger so every reveal in the app shares one timeline
 * language. Falls back to an immediate, static render for reduced motion.
 */
export function Reveal({
  children,
  delay = 0,
  className = '',
  as: Tag = 'div',
}: {
  children: ReactNode;
  delay?: number;
  className?: string;
  as?: any;
}) {
  const ref = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;

    if (prefersReducedMotion()) {
      el.style.opacity = '1';
      el.style.transform = 'none';
      return;
    }

    ensureGsap();
    el.classList.add('in');
    const tween = gsap.fromTo(
      el,
      { opacity: 0, y: 16 },
      {
        opacity: 1,
        y: 0,
        duration: MOTION.dur.slow,
        ease: MOTION.ease,
        delay: delay / 1000,
        scrollTrigger: {
          trigger: el,
          start: 'top 94%',
          once: true,
        },
      },
    );

    return () => {
      tween.scrollTrigger?.kill();
      tween.kill();
    };
  }, [delay]);

  return (
    <Tag ref={ref as any} className={`reveal ${className}`}>
      {children}
    </Tag>
  );
}
