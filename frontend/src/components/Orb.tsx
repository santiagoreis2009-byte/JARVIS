import { useId, useRef, type CSSProperties } from "react";

import "./Orb.css";
import { useOrbMotion } from "../hooks/useOrbMotion";
import { useOrbTilt } from "../hooks/useOrbTilt";
import type { OrbState } from "../types";

type OrbProps = {
  size: "hero" | "mini";
  state: OrbState;
};

// Enxame de partículas que orbita o núcleo.
// Posições fixas (sem aleatoriedade), em fração do tamanho do orbe.
const FLOATERS = Array.from({ length: 18 }, (_, i) => {
  const angle = i * 2.399963; // ângulo dourado: distribuição uniforme
  const radius = 0.95 + (((i * 7) % 9) / 9) * 0.7;

  return {
    fx: Math.cos(angle) * radius * 0.5,
    fy: Math.sin(angle) * radius * 0.5,
    fz: (((i * 5) % 11) / 10 - 0.5) * 0.7,
    size: 1.4 + ((i * 3) % 4) * 0.7,
    delay: -((i * 0.83) % 6),
    duration: 5 + ((i * 1.7) % 4),
  };
});

function Orb({ size, state }: OrbProps) {
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const rootRef = useRef<HTMLDivElement>(null);

  // Só o orbe grande reage ao rato
  useOrbTilt(rootRef, size === "hero");

  // Passagem suave entre estados
  useOrbMotion(rootRef, state);

  const bandId = `${uid}-band`;
  const coreId = `${uid}-core`;
  const haloId = `${uid}-halo`;
  const interiorId = `${uid}-interior`;

  return (
    <div
      ref={rootRef}
      className={`jv-orb jv-orb-${size}`}
      data-state={state}
      aria-hidden="true"
    >
      {/* Gradientes partilhados por todas as camadas */}
      <svg className="jv-defs" width="0" height="0" focusable="false">
        <defs>
          <linearGradient id={bandId} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#6af4ff" />
            <stop offset="1" stopColor="#00b8ff" />
          </linearGradient>

          <radialGradient id={coreId} cx="50%" cy="42%" r="62%">
            <stop offset="0" stopColor="#8aeaff" />
            <stop offset="0.5" stopColor="#12a7ec" />
            <stop offset="1" stopColor="#0a4fae" />
          </radialGradient>

          <radialGradient id={haloId}>
            <stop offset="0" stopColor="#00b8ff" stopOpacity="0.5" />
            <stop offset="1" stopColor="#00b8ff" stopOpacity="0" />
          </radialGradient>

          <radialGradient id={interiorId}>
            <stop offset="0" stopColor="#07162a" />
            <stop offset="1" stopColor="#02060c" />
          </radialGradient>
        </defs>
      </svg>

      <div className="jv-scene">
        <div className="jv-float">
          <div className="jv-tilt">
            {/* Camada 1: arcos exteriores (fundo) */}
            <div className="jv-layer jv-l-arcs">
              <svg className="jv-svg" viewBox="0 0 200 200">
                <g className="jv-spin jv-a1">
                  <circle
                    className="jv-arc1"
                    cx="100"
                    cy="100"
                    r="96"
                    fill="none"
                  />
                </g>

                <g className="jv-spin jv-a2">
                  <circle
                    className="jv-arc2"
                    cx="100"
                    cy="100"
                    r="90"
                    fill="none"
                  />
                </g>
              </svg>
            </div>

            {/* Camada 2: marcas de régua */}
            <div className="jv-layer jv-l-ticks">
              <svg className="jv-svg" viewBox="0 0 200 200">
                <g className="jv-spin jv-t1">
                  <circle
                    className="jv-ticks"
                    cx="100"
                    cy="100"
                    r="83.5"
                    fill="none"
                  />
                </g>
              </svg>
            </div>

            {/* Camada 3: corpo (interior, anel principal) */}
            <div className="jv-layer jv-l-body">
              <svg className="jv-svg" viewBox="0 0 200 200">
                <circle
                  cx="100"
                  cy="100"
                  r="76"
                  fill={`url(#${interiorId})`}
                />
                <circle
                  cx="100"
                  cy="100"
                  r="76"
                  fill={`url(#${haloId})`}
                  opacity="0.5"
                />

                <circle
                  className="jv-band"
                  cx="100"
                  cy="100"
                  r="78"
                  fill="none"
                  stroke={`url(#${bandId})`}
                />

                <g className="jv-spin jv-sweep-g">
                  <circle
                    className="jv-sweep"
                    cx="100"
                    cy="100"
                    r="78"
                    fill="none"
                  />
                </g>

                <circle
                  className="jv-dashed"
                  cx="100"
                  cy="100"
                  r="68"
                  fill="none"
                />
              </svg>
            </div>

            {/* Camada 4: anéis interiores */}
            <div className="jv-layer jv-l-inner">
              <svg className="jv-svg" viewBox="0 0 200 200">
                <g className="jv-spin jv-seg-g">
                  <circle
                    className="jv-seg"
                    cx="100"
                    cy="100"
                    r="56"
                    fill="none"
                  />
                </g>

                <g className="jv-spin jv-dots-g">
                  <circle
                    className="jv-dots"
                    cx="100"
                    cy="100"
                    r="40"
                    fill="none"
                  />
                </g>
              </svg>
            </div>

            {/* Camada 5: núcleo (frente) */}
            <div className="jv-layer jv-l-core">
              <svg className="jv-svg" viewBox="0 0 200 200">
                <g className="jv-ripple-wrap">
                  <circle
                    className="jv-ripple"
                    cx="100"
                    cy="100"
                    r="32"
                    fill="none"
                  />
                </g>

                <g className="jv-core-group">
                  <circle
                    className="jv-core"
                    cx="100"
                    cy="100"
                    r="32"
                    fill={`url(#${coreId})`}
                  />

                  <g className="jv-gaze">
                    <circle
                      className="jv-core-light"
                      cx="100"
                      cy="100"
                      r="18"
                    />
                  </g>

                  <text
                    className="jv-label"
                    x="100"
                    y="100"
                    textAnchor="middle"
                    dominantBaseline="central"
                  >
                    J.A.R.V.I.S
                  </text>
                </g>
              </svg>
            </div>

            {/* Anéis giroscópio inclinados, com satélites */}
            <div className="jv-gyro jv-g1">
              <svg className="jv-svg jv-gyro-spin" viewBox="0 0 200 200">
                <circle
                  className="jv-gyro-ring"
                  cx="100"
                  cy="100"
                  r="98"
                  fill="none"
                />
                <circle
                  className="jv-gyro-arc"
                  cx="100"
                  cy="100"
                  r="98"
                  fill="none"
                  stroke={`url(#${bandId})`}
                />
                <circle className="jv-sat" cx="100" cy="2" r="3.4" />
                <circle className="jv-sat jv-sat-b" cx="100" cy="198" r="2" />
              </svg>
            </div>

            <div className="jv-gyro jv-g2">
              <svg className="jv-svg jv-gyro-spin" viewBox="0 0 200 200">
                <circle
                  className="jv-gyro-ring"
                  cx="100"
                  cy="100"
                  r="98"
                  fill="none"
                />
                <circle
                  className="jv-gyro-arc"
                  cx="100"
                  cy="100"
                  r="98"
                  fill="none"
                  stroke={`url(#${bandId})`}
                />
                <circle className="jv-sat" cx="100" cy="2" r="2.6" />
              </svg>
            </div>

            {/* Enxame de partículas em órbita */}
            <div className="jv-swarm">
              {FLOATERS.map((f, i) => (
                <span
                  key={i}
                  className="jv-p"
                  style={
                    {
                      "--fx": f.fx,
                      "--fy": f.fy,
                      "--fz": f.fz,
                      "--ps": `${f.size}px`,
                      "--pd": `${f.delay}s`,
                      "--pt": `${f.duration}s`,
                    } as CSSProperties
                  }
                >
                  <b />
                </span>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default Orb;