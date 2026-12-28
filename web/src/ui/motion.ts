// Motion conventions (see docs/FRONTEND_RESEARCH_AND_DESIGN_DIRECTION.md §6). One system: Motion for React.
export const EASE = [0.22, 1, 0.36, 1] as const;
export const T = { fast: 0.16, base: 0.28, slow: 0.6, story: 0.9 } as const;

/** Section reveal: fades and rises once when the element first enters the viewport. */
export const reveal = {
  initial: { opacity: 0, y: 18 },
  whileInView: { opacity: 1, y: 0 },
  viewport: { once: true, amount: 0.25 },
  transition: { duration: T.slow, ease: EASE },
} as const;

export const stagger = (i: number, step = 0.07) => ({ ...reveal, transition: { ...reveal.transition, delay: i * step } });
