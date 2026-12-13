import { useEffect, type RefObject } from "react";

import { AIM_EVENT } from "../gestures/events";
import type { AimDetail } from "../gestures/events";

// Inclinação máxima, em graus
const MAX_Y = 20;
const MAX_X = 14;

// Suavidade do seguimento (0 a 1; mais baixo = mais suave)
const EASE = 0.09;

function clamp(value: number): number {
  return Math.max(-1, Math.min(1, value));
}

// Faz o orbe inclinar-se na direção do rato e, com os gestos ligados,
// na direção da mão (evento AIM_EVENT).
// Escreve diretamente variáveis CSS no elemento (sem re-renders do React).
export function useOrbTilt(
  ref: RefObject<HTMLElement | null>,
  enabled: boolean,
) {
  useEffect(() => {
    const el = ref.current;

    if (!el || !enabled) return;

    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    let targetX = 0;
    let targetY = 0;
    let currentX = 0;
    let currentY = 0;
    let raf = 0;

    const apply = () => {
      el.style.setProperty("--ry", `${(currentX * MAX_Y).toFixed(2)}deg`);
      el.style.setProperty("--rx", `${(-currentY * MAX_X).toFixed(2)}deg`);
      el.style.setProperty("--gx", currentX.toFixed(3));
      el.style.setProperty("--gy", currentY.toFixed(3));
    };

    const tick = () => {
      currentX += (targetX - currentX) * EASE;
      currentY += (targetY - currentY) * EASE;

      apply();

      const settled =
        Math.abs(targetX - currentX) < 0.002 &&
        Math.abs(targetY - currentY) < 0.002;

      // Pára de animar quando chega ao destino
      raf = settled ? 0 : requestAnimationFrame(tick);
    };

    const kick = () => {
      if (!raf) {
        raf = requestAnimationFrame(tick);
      }
    };

    // Aponta para um ponto do ecrã (em píxeis)
    const aimAt = (clientX: number, clientY: number) => {
      const rect = el.getBoundingClientRect();

      targetX = clamp(
        (clientX - (rect.left + rect.width / 2)) / (window.innerWidth / 2),
      );

      targetY = clamp(
        (clientY - (rect.top + rect.height / 2)) / (window.innerHeight / 2),
      );

      kick();
    };

    const onMove = (event: PointerEvent) => {
      aimAt(event.clientX, event.clientY);
    };

    const onLeave = () => {
      targetX = 0;
      targetY = 0;
      kick();
    };

    const onAim = (event: Event) => {
      const detail = (event as CustomEvent<AimDetail>).detail;

      if (detail) {
        aimAt(detail.x * window.innerWidth, detail.y * window.innerHeight);
      } else {
        onLeave();
      }
    };

    window.addEventListener("pointermove", onMove, { passive: true });
    window.addEventListener("blur", onLeave);
    window.addEventListener(AIM_EVENT, onAim);
    document.documentElement.addEventListener("pointerleave", onLeave);

    return () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("blur", onLeave);
      window.removeEventListener(AIM_EVENT, onAim);
      document.documentElement.removeEventListener("pointerleave", onLeave);

      cancelAnimationFrame(raf);
    };
  }, [ref, enabled]);
}