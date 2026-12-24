import "./HoloDesk.css";

import ChatInput from "./ChatInput";
import ChatWindow from "./ChatWindow";
import Clock from "./Clock";
import Orb from "./Orb";
import { stateLine } from "../utils/phrases";
import StatusBar from "./StatusBar";
import Waveform from "./Waveform";

import { useSystemMetrics } from "../hooks/useSystemMetrics";
import type {
  BackendStatus,
  LlmStatus,
  Message,
  OrbState,
  SystemMetrics,
} from "../types";

type HoloDeskProps = {
  messages: Message[];
  isLoading: boolean;
  orbState: OrbState;
  activity: string;
  status: BackendStatus;
  llm: LlmStatus;
  latency: number | null;
  onSend: (text: string) => void;
  onStop: () => void;
  onRegenerate: () => void;
  onClose: () => void;
};

type Tone = "ok" | "bad" | "dim";

const CORE_LABEL: Record<OrbState, string> = {
  idle: "Em espera",
  listening: "A ouvir",
  speaking: "A falar",
  thinking: "A pensar",
  working: "A executar",
  responding: "A responder",
  offline: "Offline",
};

function oneDecimal(value: number): string {
  return value.toLocaleString("pt-PT", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });
}

function modelText(llm: LlmStatus): { value: string; tone: Tone } {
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

// Linha "nome ... valor" (usa os estilos gerais .stat-row)
function StatRow({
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

      <span key={value} className={`stat-value stat-flash val-${tone}`}>
        {value}
      </span>
    </div>
  );
}

// Barra de utilização: laranja a partir de 75%, vermelha a partir de 90%
function HoloMeter({
  label,
  value,
  percent,
}: {
  label: string;
  value: string;
  percent: number | null;
}) {
  const safe = percent === null ? 0 : Math.max(0, Math.min(100, percent));
  const level = safe >= 90 ? " hot" : safe >= 75 ? " warm" : "";

  return (
    <div className={`holo-meter${level}`}>
      <div className="holo-meter-head">
        <span>{label}</span>
        <span className="holo-meter-value">{value}</span>
      </div>

      <div className="holo-meter-track">
        <div className="holo-meter-fill" style={{ width: `${safe}%` }} />
      </div>
    </div>
  );
}

function ComputerPanel({ metrics }: { metrics: SystemMetrics | null }) {
  if (!metrics) {
    return <p className="holo-note">Sem dados do computador.</p>;
  }

  const { cpu, ram, disk, gpu } = metrics;

  const vramPercent =
    gpu && gpu.vram_used_gb !== null && gpu.vram_total_gb
      ? (gpu.vram_used_gb / gpu.vram_total_gb) * 100
      : null;

  return (
    <>
      <HoloMeter
        label="CPU"
        value={`${Math.round(cpu.percent)}%`}
        percent={cpu.percent}
      />

      <HoloMeter
        label="RAM"
        value={`${oneDecimal(ram.used_gb)} / ${oneDecimal(ram.total_gb)} GB`}
        percent={ram.percent}
      />

      {disk && (
        <HoloMeter
          label={`Disco ${disk.mount}`}
          value={`${oneDecimal(disk.free_gb)} GB livres`}
          percent={disk.percent}
        />
      )}

      {gpu && (
        <>
          <HoloMeter
            label="GPU"
            value={gpu.percent === null ? "n/d" : `${gpu.percent}%`}
            percent={gpu.percent}
          />

          <HoloMeter
            label="VRAM"
            value={
              gpu.vram_used_gb !== null && gpu.vram_total_gb !== null
                ? `${oneDecimal(gpu.vram_used_gb)} / ${oneDecimal(
                    gpu.vram_total_gb,
                  )} GB`
                : "n/d"
            }
            percent={vramPercent}
          />

          {gpu.temperature !== null && (
            <StatRow
              label="Temp. GPU"
              value={`${gpu.temperature} °C`}
              tone={gpu.temperature >= 85 ? "bad" : "dim"}
            />
          )}
        </>
      )}
    </>
  );
}

function HoloDesk({
  messages,
  isLoading,
  orbState,
  activity,
  status,
  llm,
  latency,
  onSend,
  onStop,
  onRegenerate,
  onClose,
}: HoloDeskProps) {
  // Só lê o computador com o backend online
  const { metrics, failed } = useSystemMetrics(status === "online");

  const shown = status === "online" && !failed ? metrics : null;

  // Só a última troca de mensagens: o modo holo não é para ler conversas
  const tail = messages.slice(-2);

  const backendLabel =
    status === "online"
      ? "Online"
      : status === "offline"
        ? "Offline"
        : "A ligar";

  const backendTone: Tone =
    status === "online" ? "ok" : status === "offline" ? "bad" : "dim";

  const model = modelText(llm);

  return (
    <section className="holo" aria-label="Modo holo">
      <header className="holo-top">
        <div>
          <h1 className="holo-title">JARVIS</h1>
          <p className="holo-sub">Modo holo</p>
        </div>

        <div className="holo-top-right">
          <StatusBar status={status} llm={llm} isThinking={isLoading} activity={activity} />

          <button
            className="holo-exit"
            onClick={onClose}
            aria-label="Sair do modo holo"
          >
            Sair · Esc
          </button>
        </div>
      </header>

      <aside className="holo-side holo-left">
        <section className="holo-panel">
          <h3 className="holo-panel-title">Computador</h3>

          <ComputerPanel metrics={shown} />
        </section>
      </aside>

      <div className="holo-center">
        <Orb size="hero" state={orbState} />

        <p className={`holo-state ${orbState}`}>{CORE_LABEL[orbState]}</p>

        <p className="holo-hint">{stateLine(orbState, activity)}</p>

        <Waveform state={orbState} />
      </div>

      <aside className="holo-side holo-right">
        <Clock />

        <section className="holo-panel">
          <h3 className="holo-panel-title">Sistema</h3>

          <StatRow label="Backend" value={backendLabel} tone={backendTone} />
          <StatRow label="Modelo" value={model.value} tone={model.tone} />
          <StatRow
            label="Latência"
            value={latency !== null ? `${latency} ms` : "—"}
          />
        </section>
      </aside>

      <div className="holo-bottom">
        {tail.length > 0 ? (
          <div className="holo-tail">
            <ChatWindow
              messages={tail}
              isLoading={isLoading}
              onRegenerate={onRegenerate}
              onChoice={onSend}
            />
          </div>
        ) : (
          <p className="holo-hint">Escreve ao JARVIS para começar.</p>
        )}

        <ChatInput
          draft={null}
          onSend={onSend}
          onStop={onStop}
          disabled={isLoading}
        />
      </div>
    </section>
  );
}

export default HoloDesk;