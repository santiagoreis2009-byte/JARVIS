import "./Widgets.css";

import Clock from "./Clock";
import ScreenVisionPanel from "./ScreenVisionPanel";

import { useBattery } from "../hooks/useBattery";
import { useNetwork } from "../hooks/useNetwork";
import { useSystemMetrics } from "../hooks/useSystemMetrics";
import type { ScreenVisionController } from "../hooks/useScreenVision";
import type {
  BackendStatus,
  LlmStatus,
  OrbState,
  SystemMetrics,
} from "../types";

type WidgetsProps = {
  status: BackendStatus;
  llm: LlmStatus;
  latency: number | null;
  orbState: OrbState;
  messageCount: number;
  screen: ScreenVisionController;
};

type Tone = "ok" | "bad" | "dim";

const CORE_STATE: Record<OrbState, { label: string; tone: Tone }> = {
  idle: { label: "Em espera", tone: "dim" },
  listening: { label: "A ouvir", tone: "ok" },
  speaking: { label: "A falar", tone: "ok" },
  thinking: { label: "A pensar", tone: "ok" },
  working: { label: "A executar", tone: "ok" },
  responding: { label: "A responder", tone: "ok" },
  offline: { label: "Offline", tone: "bad" },
};

function oneDecimal(value: number): string {
  return value.toLocaleString("pt-PT", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });
}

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

// Barra de utilização: laranja a partir de 75%, vermelha a partir de 90%
function Meter({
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
    <div className={`meter${level}`}>
      <div className="meter-head">
        <span className="meter-label">{label}</span>
        <span className="meter-value">{value}</span>
      </div>

      <div className="meter-track">
        <div className="meter-fill" style={{ width: `${safe}%` }} />
      </div>
    </div>
  );
}

function ComputerMeters({ metrics }: { metrics: SystemMetrics }) {
  const { cpu, ram, disk, gpu } = metrics;

  const vramPercent =
    gpu && gpu.vram_used_gb !== null && gpu.vram_total_gb
      ? (gpu.vram_used_gb / gpu.vram_total_gb) * 100
      : null;

  return (
    <>
      <Meter
        label="CPU"
        value={`${Math.round(cpu.percent)}%`}
        percent={cpu.percent}
      />

      <Meter
        label="RAM"
        value={`${oneDecimal(ram.used_gb)} / ${oneDecimal(ram.total_gb)} GB`}
        percent={ram.percent}
      />

      {disk && (
        <Meter
          label={`Disco ${disk.mount}`}
          value={`${oneDecimal(disk.free_gb)} GB livres`}
          percent={disk.percent}
        />
      )}

      {gpu ? (
        <>
          <Meter
            label="GPU"
            value={gpu.percent === null ? "n/d" : `${gpu.percent}%`}
            percent={gpu.percent}
          />

          <Meter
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
            <Row
              label="Temp. GPU"
              value={`${gpu.temperature} °C`}
              tone={gpu.temperature >= 85 ? "bad" : "dim"}
            />
          )}

          <p className="gpu-name" title={gpu.name}>
            {gpu.name}
          </p>
        </>
      ) : (
        <Row label="GPU" value="n/d" />
      )}
    </>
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
  screen,
}: WidgetsProps) {
  const network = useNetwork();
  const battery = useBattery();

  // Só lê o computador com o backend online
  const { metrics, failed } = useSystemMetrics(status === "online");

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

  // Sem ligação, não se mostram valores velhos
  const shown = status === "online" && !failed ? metrics : null;

  return (
    <aside className="widgets">
      <Clock />

      <ScreenVisionPanel screen={screen} />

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
        <h3 className="widget-title">Computador</h3>

        {shown ? (
          <ComputerMeters metrics={shown} />
        ) : (
          <p className="widget-note">
            {status === "online" && !failed
              ? "A ler o computador…"
              : "Sem dados do computador."}
          </p>
        )}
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