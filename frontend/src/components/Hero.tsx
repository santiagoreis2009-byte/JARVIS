import Orb from "./Orb";
import Waveform from "./Waveform";
import type { BackendStatus, Issue, OrbState } from "../types";

type HeroProps = {
  status: BackendStatus;
  state: OrbState;
  issue: Issue;
};

type Tone = "warm" | "cyan" | "danger" | "muted";

function describe(
  status: BackendStatus,
  state: OrbState,
  issue: Issue,
): { title: string; tone: Tone; line: string } {
  if (state === "thinking") {
    return {
      title: "A processar",
      tone: "cyan",
      line: "A executar pedido // aguarda resposta",
    };
  }

  if (state === "responding") {
    return { title: "A responder", tone: "cyan", line: "Resposta pronta" };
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
    line: "Núcleo estável // à espera de comando",
  };
}

function Hero({ status, state, issue }: HeroProps) {
  const info = describe(status, state, issue);

  return (
    <section className="hero">
      <div className="stage">
        <i className="corner tl" />
        <i className="corner tr" />
        <i className="corner bl" />
        <i className="corner br" />

        <Orb size="hero" state={state} />

        <p className="stage-kicker">Núcleo de inteligência local</p>
        <p className={`stage-state tone-${info.tone}`}>{info.title}</p>

        <Waveform state={state} />

        <p className="stage-line">{info.line}</p>
      </div>
    </section>
  );
}

export default Hero;