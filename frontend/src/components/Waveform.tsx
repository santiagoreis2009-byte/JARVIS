import type { CSSProperties } from "react";

import type { OrbState } from "../types";

type WaveformProps = {
  state: OrbState;
};

const BAR_COUNT = 48;

// Valores fixos (sem aleatoriedade) para o desenho ser sempre igual
const BARS = Array.from({ length: BAR_COUNT }, (_, i) => {
  const envelope = Math.sin((i / (BAR_COUNT - 1)) * Math.PI);
  const jitter = 0.55 + 0.45 * Math.abs(Math.sin(i * 12.9898));

  return {
    h: 0.25 + envelope * jitter * 0.75,
    d: 0.7 + (i % 7) * 0.13,
    delay: (i % 11) * -0.17,
  };
});

function Waveform({ state }: WaveformProps) {
  return (
    <div className="wave" data-state={state} aria-hidden="true">
      {BARS.map((bar, i) => (
        <span
          key={i}
          className="wave-bar"
          style={
            {
              "--h": bar.h,
              "--d": `${bar.d}s`,
              animationDelay: `${bar.delay}s`,
            } as CSSProperties
          }
        />
      ))}
    </div>
  );
}

export default Waveform;