import "./Widgets.css";

import Clock from "./Clock";

import { useBattery } from "../hooks/useBattery";
import { useNetwork } from "../hooks/useNetwork";
import type { BackendStatus, LlmStatus, OrbState } from "../types";

type WidgetsProps = {
  status: BackendStatus;
  llm: LlmStatus;
  latency: number | null;
  orbState: OrbState;
  messageCount: number;
};

type Tone = "ok" | "bad" | "dim";

const CORE_STATE: Record<OrbState, { label: string; tone: Tone }> = {
  idle: { label: "Em espera", tone: "dim" },
  thinking: { label: "A processar", tone: "ok" },
  responding: { label: "A responder", tone: "ok" },
  offline: { label: "Offline", tone: "bad" },
};

function Row({
  label,
  value,
  tone = "dim",
}: {
  label: string;
  value: string;
  tone?: Tone;
}) {
  return (
    <div className="stat-row">
      <span className="stat-label">{label}</span>

      {/* O key faz o valor "piscar" sempre que muda */}
      <span key={value} className={`stat-value stat-flash val-${tone}`}>
        {value}
      </span>
    </div>
  );
}

function modelRow(llm: LlmStatus): { value: string; tone: Tone } {
  switch (llm.state) {
    case "online":
      return { value: llm.model ?? "Pronto", tone: "ok" };

    case "model_missing":
      return { value: "Em falta", tone: "bad" };

    case "offline":
      return { value: "Ollama offline", tone: "bad" };

    default:
      return { value: "A verificar", tone: "dim" };
  }
}

function modelHint(llm: LlmStatus): string | null {
  if (llm.state === "offline") {
    return "Abre a aplicação Ollama ou corre: ollama serve";
  }

  if (llm.state === "model_missing") {
    return `Descarrega o modelo: ollama pull ${llm.model ?? ""}`.trim();
  }

  return null;
}

function Widgets({
  status,
  llm,
  latency,
  orbState,
  messageCount,
}: WidgetsProps) {
  const network = useNetwork();
  const battery = useBattery();

  const backendLabel =
    status === "online"
      ? "Online"
      : status === "offline"
        ? "Offline"
        : "A ligar";

  const backendTone: Tone =
    status === "online" ? "ok" : status === "offline" ? "bad" : "dim";

  let batteryLabel = "n/d";

  if (battery) {
    batteryLabel = `${Math.round(battery.level * 100)}%${
      battery.charging ? " · a carregar" : ""
    }`;
  }

  const core = CORE_STATE[orbState];
  const model = modelRow(llm);
  const hint = modelHint(llm);

  return (
    <aside className="widgets">
      <Clock />

      <section className="widget">
        <h3 className="widget-title">Sistema</h3>

        <Row label="Backend" value={backendLabel} tone={backendTone} />

        <Row label="Modelo" value={model.value} tone={model.tone} />

        <Row
          label="Latência"
          value={latency !== null ? `${latency} ms` : "—"}
        />

        <Row
          label="Rede"
          value={network.online ? "Ligada" : "Sem rede"}
          tone={network.online ? "ok" : "bad"}
        />

        <Row
          label="Débito estimado"
          value={network.downlink !== null ? `${network.downlink} Mbps` : "n/d"}
        />

        <Row label="Bateria" value={batteryLabel} />

        {hint && <p className="widget-hint">{hint}</p>}
      </section>

      <section className="widget">
        <h3 className="widget-title">Sessão</h3>

        <Row label="Núcleo" value={core.label} tone={core.tone} />
        <Row label="Mensagens enviadas" value={String(messageCount)} />
      </section>
    </aside>
  );
}

export default Widgets;