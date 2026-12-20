import { useEffect, useRef } from "react";
import type { VoiceActivity } from "../voice/activity";
import { smooth, speechTarget } from "../voice/envelope";
import { onSpeechPulse } from "../voice/speech";

// Faz a orbe (e a onda) pulsar enquanto o JARVIS fala ou te ouve.
// Escreve duas coisas no <html>, que o VoiceFx.css usa:
//   data-voice="speaking" | "listening"
//   --voice-level: 0 a 1
// Não passa pelo React a cada fotograma, por isso não pesa.
export function useVoiceFx(activity: VoiceActivity, micLevel: number) {
  const mic = useRef(micLevel);
  const level = useRef(0);

  useEffect(() => {
    mic.current = micLevel;
  }, [micLevel]);

  const active = activity === "speaking" || activity === "listening";

  useEffect(() => {
    const root = document.documentElement;

    let frame = 0;
    let spike = 0;
    let talking = activity === "speaking";

    const off = onSpeechPulse((pulse) => {
      if (pulse === "start") talking = true;
      else if (pulse === "end") talking = false;
      else spike = 1;
    });

    if (active) {
      root.setAttribute("data-voice", activity);
    }

    const started = performance.now();

    const tick = (now: number) => {
      let target = 0;

      if (active && activity === "speaking") {
        target = speechTarget((now - started) / 1000, talking, spike);
        spike *= 0.88;
      } else if (active) {
        target = Math.min(1, mic.current * 1.15);
      }

      level.current = smooth(level.current, target);

      root.style.setProperty("--voice-level", level.current.toFixed(3));

      // Parado e já apagado: tira o efeito e pára o ciclo
      if (!active && level.current < 0.01) {
        level.current = 0;
        root.removeAttribute("data-voice");
        root.style.removeProperty("--voice-level");
        return;
      }

      frame = window.requestAnimationFrame(tick);
    };

    frame = window.requestAnimationFrame(tick);

    return () => {
      window.cancelAnimationFrame(frame);
      off();
    };
  }, [active, activity]);

  // Ao sair do ecrã, limpa tudo
  useEffect(() => {
    const root = document.documentElement;

    return () => {
      root.removeAttribute("data-voice");
      root.style.removeProperty("--voice-level");
    };
  }, []);
}