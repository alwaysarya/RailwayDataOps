/**
 * One shared chart palette so every visualisation in the app speaks the same
 * colour language. These are Apple system colours: vivid enough to separate
 * series, restrained enough to sit quietly inside neutral cards.
 */
export const CHART_PALETTE = [
  '#0a84ff', // blue
  '#30d158', // green
  '#ff9f0a', // orange
  '#ff453a', // red
  '#5e5ce6', // indigo
  '#40c8e0', // teal
  '#bf5af2', // purple
  '#ff375f', // pink
] as const;

export function chartColor(index: number): string {
  return CHART_PALETTE[index % CHART_PALETTE.length];
}

/** Semantic colours for job / status distributions. */
export const JOB_COLORS: Record<string, string> = {
  completed: '#30d158',
  running: '#0a84ff',
  queued: '#ff9f0a',
  failed: '#ff453a',
  cancelled: '#8e8e93',
};
