import { useEffect, useRef, type RefObject } from "react";

import type { OrbState } from "../types";

type Motion = {
  spin: number;
  pulse: number;
  ripple: number;
};

// Velocidade de cada estado, em relação à base definida no Orb.css
const MOTION: Record<OrbState, Motion> = {
  idle: { spin: 1, pulse: 1, ripple: 1 },
  listening: { spin: 1, pulse: 2.5, ripple: 0.75 },
  thinking: { spin: 4, pulse: 4, ripple: 1.15 },
  working: { spin: 3, pulse: 2.5, ripple: 1.4 },
  responding: { spin: 2, pulse: 4, ripple: 1.9 },
  speaking: { spin: 2, pulse: 5.6, ripple: 2 },
  offline: { spin: 0.27, pulse: 0.56, ripple: 0.5 },
};

// Quanto demora (ms) a aproximar-se da nova velocidade
const SMOOTHING_MS = 380;

function rateFor(animation: Animation, motion: Motion): number | null {
  const name = (animation as CSSAnimation).animationName;

  if (!name) return null;
  if (name === "jv-ripple") return motion.ripple;
  if (name === "jv-breathe" || name === "jv-core") return motion.pulse;
  if (name === "jv-spin" || name === "jv-orbit-y") return motion.spin;
  if (name.startsWith("jv-precess")) return motion.spin;

  return null;
}

// Acelera e abranda as animações do orbe aos poucos. Mudar a duração no
// CSS fazia os anéis "saltar" de posição; mudar a velocidade não.
export function useOrbMotion(
  ref: RefObject<HTMLElement | null>,
  state: OrbState,
) {
  const current = useRef<Motion | null>(null);

  useEffect(() => {
    const root = ref.current;

    if (!root?.getAnimations) return;

    const target = MOTION[state];
    const motion = current.current ?? { ...target };
    current.current = motion;

    let frame = 0;
    let last = performance.now();

    const step = (now: number) => {
      const blend = 1 - Math.exp(-Math.max(0, now - last) / SMOOTHING_MS);
      let moving = false;
      last = now;

      for (const key of ["spin", "pulse", "ripple"] as const) {
        motion[key] += (target[key] - motion[key]) * blend;

        if (Math.abs(target[key] - motion[key]) > 0.01) {
          moving = true;
        } else {
          motion[key] = target[key];
        }
      }

      for (const animation of root.getAnimations({ subtree: true })) {
        const rate = rateFor(animation, motion);

        if (rate !== null) animation.playbackRate = rate;
      }

      if (moving) frame = requestAnimationFrame(step);
    };

    frame = requestAnimationFrame(step);

    return () => cancelAnimationFrame(frame);
  }, [ref, state]);
}
