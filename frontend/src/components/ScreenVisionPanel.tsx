import "./ScreenVision.css";

import { useEffect, useState } from "react";

import type { ScreenVisionController } from "../hooks/useScreenVision";
import type { ScreenSurface } from "../services/perception";

type ScreenVisionPanelProps = {
  screen: ScreenVisionController;
};

const SURFACE_TEXT: Record<ScreenSurface, string> = {
  monitor: "Ecrã inteiro",
  window: "Janela",
  browser: "Separador do browser",
  unknown: "Ecrã",
};

// Relógio de 1 s, só enquanto o ecrã está partilhado
function useNow(active: boolean): number {
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (!active) return;

    const id = window.setInterval(() => setNow(Date.now()), 1000);

    return () => window.clearInterval(id);
  }, [active]);

  return now;
}

function ScreenVisionPanel({ screen }: ScreenVisionPanelProps) {
  const [question, setQuestion] = useState("");

  const active = screen.phase === "active";
  const now = useNow(active);

  let stateLabel = "Inativo";
  let tone = "dim";

  if (screen.phase === "requesting") {
    stateLabel = "A pedir autorização";
  } else if (active) {
    stateLabel = screen.analyzing ? "A analisar" : "A partilhar";
    tone = "ok";
  }

  const age =
    screen.lastFrameAt !== null
      ? Math.max(0, Math.round((now - screen.lastFrameAt) / 1000))
      : null;

  function submit() {
    if (!active || screen.analyzing) return;

    void screen.analyze(question);
  }

  return (
    <section className="widget screen-vision">
      <h3 className="widget-title">Visão do ecrã</h3>

      <div className="stat-row">
        <span className="stat-label">Estado</span>
        <span className={`stat-value val-${tone}`}>{stateLabel}</span>
      </div>

      {active && screen.source && (
        <>
          <video
            className="screen-preview"
            autoPlay
            muted
            playsInline
            ref={(element) => {
              if (element && element.srcObject !== screen.stream) {
                element.srcObject = screen.stream;
              }
            }}
          />

          <p className="screen-source" title={screen.source.label}>
            Origem: {SURFACE_TEXT[screen.source.surface]}
            {screen.source.label ? ` · ${screen.source.label}` : ""}
          </p>

          <div className="stat-row">
            <span className="stat-label">Última captura</span>
            <span className="stat-value val-dim">
              {age === null ? "—" : `há ${age} s`}
            </span>
          </div>
        </>
      )}

      <div className="screen-actions">
        {active ? (
          <button
            type="button"
            className="screen-button stop"
            onClick={() => {
              void screen.stop();
            }}
          >
            Parar partilha
          </button>
        ) : (
          <button
            type="button"
            className="screen-button"
            disabled={screen.phase === "requesting"}
            onClick={() => {
              void screen.start();
            }}
          >
            Partilhar ecrã
          </button>
        )}
      </div>

      {active && (
        <div className="screen-ask">
          <input
            className="screen-question"
            type="text"
            placeholder="Pergunta sobre o ecrã (opcional)"
            value={question}
            disabled={screen.analyzing}
            onChange={(event) => setQuestion(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                submit();
              }
            }}
          />

          <button
            type="button"
            className="screen-button"
            disabled={screen.analyzing}
            onClick={submit}
          >
            {screen.analyzing ? "A analisar…" : "Analisar agora"}
          </button>
        </div>
      )}

      {screen.analyzing && (
        <p className="screen-note">
          A analisar localmente. Pode demorar cerca de um minuto.
        </p>
      )}

      {screen.error && (
        <p className="screen-error" role="alert">
          {screen.error}
        </p>
      )}

      {screen.report && (
        <div className="screen-report">
          <p className="screen-report-text">{screen.report.text}</p>

          <p className="screen-report-meta">
            {screen.report.model} · {screen.report.surface_label} ·{" "}
            {screen.report.elapsed_seconds} s
          </p>
        </div>
      )}

      {!active && !screen.error && (
        <p className="screen-note">
          A imagem fica só em memória e é analisada neste computador. Podes
          parar a qualquer momento.
        </p>
      )}
    </section>
  );
}

export default ScreenVisionPanel;