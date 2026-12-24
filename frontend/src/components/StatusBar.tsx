import type { BackendStatus, LlmStatus } from "../types";

type StatusBarProps = {
  status: BackendStatus;
  llm: LlmStatus;
  isThinking: boolean;
  activity: string;
};

function resolveStatus(
  status: BackendStatus,
  llm: LlmStatus,
  isThinking: boolean,
  activity: string,
) {
  if (isThinking) {
    return { className: "status-thinking", label: `${activity || "A pensar"}…` };
  }

  if (status === "offline") {
    return { className: "status-offline", label: "Offline" };
  }

  if (status === "checking") {
    return { className: "status-checking", label: "A ligar..." };
  }

  if (llm.state === "offline") {
    return { className: "status-offline", label: "Sem modelo" };
  }

  if (llm.state === "model_missing") {
    return { className: "status-offline", label: "Modelo em falta" };
  }

  return { className: "status-online", label: "Online" };
}

function StatusBar({ status, llm, isThinking, activity }: StatusBarProps) {
  const { className, label } = resolveStatus(
    status,
    llm,
    isThinking,
    activity,
  );

  return (
    <div className={`status-pill ${className}`} role="status">
      <span className="status-dot" />
      {label}
      {status === "online" && llm.model && (
        <span className="status-model" title="Modelo em uso">
          {llm.model}
        </span>
      )}
    </div>
  );
}

export default StatusBar;