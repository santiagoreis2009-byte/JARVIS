import { useEffect, useState } from "react";

import Orb from "./Orb";
import { fetchMemories } from "../services/api";
import { greeting, stateLine } from "../utils/phrases";
import Waveform from "./Waveform";
import type { BackendStatus, Issue, OrbState } from "../types";

type HeroProps = {
  status: BackendStatus;
  state: OrbState;
  issue: Issue;
  activity: string;
};

type Tone = "warm" | "cyan" | "danger" | "muted";

function describe(
  status: BackendStatus,
  state: OrbState,
  issue: Issue,
  activity: string,
): { title: string; tone: Tone; line: string } {
  if (state === "thinking" || state === "working") {
    return {
      title: state === "working" ? "A executar" : "A pensar",
      tone: "cyan",
      line: stateLine(state, activity),
    };
  }

  if (state === "responding") {
    return { title: "A responder", tone: "cyan", line: stateLine(state) };
  }

  if (state === "listening" || state === "speaking") {
    return {
      title: state === "listening" ? "A ouvir" : "A falar",
      tone: "cyan",
      line: stateLine(state),
    };
  }

  if (issue === "backend") {
    return {
      title: "Sem ligação",
      tone: "danger",
      line: "Backend inacessível // arranca o servidor",
    };
  }

  if (issue === "ollama") {
    return {
      title: "Sem modelo",
      tone: "danger",
      line: "Ollama não responde // abre o Ollama",
    };
  }

  if (issue === "model") {
    return {
      title: "Modelo em falta",
      tone: "danger",
      line: "Modelo não descarregado // ver painel Sistema",
    };
  }

  if (status === "checking") {
    return {
      title: "A ligar",
      tone: "muted",
      line: "A verificar o núcleo...",
    };
  }

  return {
    title: "Em espera",
    tone: "warm",
    line: stateLine("idle"),
  };
}

function Hero({ status, state, issue, activity }: HeroProps) {
  const info = describe(status, state, issue, activity);
  const [name, setName] = useState("");
  const [now, setNow] = useState(() => new Date());

  // O nome vem da memória, se lá estiver
  useEffect(() => {
    if (status !== "online") return;

    fetchMemories()
      .then((items) =>
        setName(items.find((item) => item.key === "nome")?.value ?? ""),
      )
      .catch(() => {
        // Sem nome, a saudação continua a aparecer
      });
  }, [status]);

  // A saudação muda com a hora, mesmo com a página aberta
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 60_000);

    return () => window.clearInterval(timer);
  }, []);

  return (
    <section className="hero">
      <div className="stage">
        <i className="corner tl" />
        <i className="corner tr" />
        <i className="corner bl" />
        <i className="corner br" />

        <Orb size="hero" state={state} />

        <p className="stage-kicker">{greeting(now, name)}</p>
        <p className={`stage-state tone-${info.tone}`}>{info.title}</p>

        <Waveform state={state} />

        <p className="stage-line">{info.line}</p>
      </div>
    </section>
  );
}

export default Hero;