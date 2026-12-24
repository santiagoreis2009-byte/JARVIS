import type { ReactNode } from "react";

import "./Sidebar.css";
import Orb from "./Orb";
import type { OrbState, View } from "../types";

type SidebarProps = {
  orbState: OrbState;
  disabled: boolean;
  view: View;
  showWidgets: boolean;
  gesturesOn: boolean;
  onViewChange: (view: View) => void;
  onToggleWidgets: () => void;
  onToggleGestures: () => void;
  onEnterHolo: () => void;
  onNewChat: () => void;
  onSend: (text: string) => void;
  onPrefill: (text: string) => void;
};

function Icon({ children }: { children: ReactNode }) {
  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {children}
    </svg>
  );
}

function Sidebar({
  orbState,
  disabled,
  view,
  showWidgets,
  gesturesOn,
  onViewChange,
  onToggleWidgets,
  onToggleGestures,
  onEnterHolo,
  onNewChat,
  onSend,
  onPrefill,
}: SidebarProps) {
  return (
    <aside className="sidebar">
      <div className="side-brand">
        <Orb size="mini" state={orbState} />

        <div>
          <p className="side-title">JARVIS</p>
          <p className="side-sub">Local-first</p>
        </div>
      </div>

      <button className="side-new" disabled={disabled} onClick={onNewChat}>
        <Icon>
          <path d="M12 5v14M5 12h14" />
        </Icon>
        Nova conversa
      </button>

      <p className="side-section">Navegação</p>

      <button
        className={`side-item${view === "chat" ? " active" : ""}`}
        onClick={() => onViewChange("chat")}
      >
        <Icon>
          <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
        </Icon>
        Conversa
      </button>

      <button
        className={`side-item${view === "history" ? " active" : ""}`}
        onClick={() => onViewChange("history")}
      >
        <Icon>
          <path d="M3 12a9 9 0 1 0 3-6.7L3 8" />
          <path d="M3 3v5h5" />
          <path d="M12 7v5l3 2" />
        </Icon>
        Histórico
      </button>

      <button
        className={`side-item${view === "memory" ? " active" : ""}`}
        onClick={() => onViewChange("memory")}
      >
        <Icon>
          <ellipse cx="12" cy="6" rx="7" ry="3" />
          <path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6" />
          <path d="M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6" />
        </Icon>
        Memória
      </button>

      <button
        type="button"
        className={`side-item${view === "knowledge" ? " active" : ""}`}
        onClick={() => onViewChange("knowledge")}
      >
        <Icon>
          <circle cx="6" cy="7" r="2.2" />
          <circle cx="18" cy="6" r="2.2" />
          <circle cx="12" cy="18" r="2.2" />
          <circle cx="19" cy="15" r="1.6" />
          <path d="M8 7.4l8-1.1M7.2 9l3.7 7M14 17.4l3.8-1.5M17.6 7.8l1 5.8M8.1 7.6l7.7 7.2" />
        </Icon>
        Conhecimento
      </button>

      <button
        type="button"
        className={`side-item${view === "tasks" ? " active" : ""}`}
        onClick={() => onViewChange("tasks")}
      >
        <Icon>
          <path d="M10 6h10M10 12h10M10 18h10M4 6l1 1 2-2M4 12l1 1 2-2M4 18l1 1 2-2" />
        </Icon>
        Tarefas
      </button>

      <button
        type="button"
        className={`side-item${view === "activity" ? " active" : ""}`}
        onClick={() => onViewChange("activity")}
      >
        <Icon>
          <path d="M3 12h4l3-8 4 16 3-8h4" />
        </Icon>
        Atividade
      </button>

      <p className="side-section">Atalhos</p>

      <button
        className="side-item"
        disabled={disabled}
        onClick={() => onSend("Que horas são?")}
      >
        <Icon>
          <circle cx="12" cy="12" r="9" />
          <path d="M12 7v5l3 2" />
        </Icon>
        Hora atual
      </button>

      <button className="side-item" onClick={() => onPrefill("Quanto é ")}>
        <Icon>
          <rect x="5" y="3" width="14" height="18" rx="2" />
          <path d="M8 7h8M8 12h.01M12 12h.01M16 12h.01M8 16h.01M12 16h.01M16 16h.01" />
        </Icon>
        Calculadora
      </button>

      <div className="side-spacer" />

      <button className="side-item" onClick={onEnterHolo}>
        <Icon>
          <path d="M8 3H5a2 2 0 0 0-2 2v3" />
          <path d="M21 8V5a2 2 0 0 0-2-2h-3" />
          <path d="M3 16v3a2 2 0 0 0 2 2h3" />
          <path d="M16 21h3a2 2 0 0 0 2-2v-3" />
        </Icon>
        Modo holo
      </button>

      <button
        className={`side-item side-toggle${gesturesOn ? " on" : ""}`}
        aria-pressed={gesturesOn}
        onClick={onToggleGestures}
      >
        <Icon>
          <path d="M18 11V6a2 2 0 0 0-4 0" />
          <path d="M14 10V4a2 2 0 0 0-4 0v2" />
          <path d="M10 10.5V6a2 2 0 0 0-4 0v8" />
          <path d="M18 8a2 2 0 1 1 4 0v6a8 8 0 0 1-8 8h-2c-2.8 0-4.5-.86-5.99-2.34l-3.6-3.6a2 2 0 0 1 2.83-2.82L7 15" />
        </Icon>
        Gestos
        {gesturesOn && <span className="side-live">câmara</span>}
      </button>

      <button className="side-item" onClick={onToggleWidgets}>
        <Icon>
          <rect x="3" y="4" width="18" height="16" rx="2" />
          <path d="M15 4v16" />
        </Icon>
        {showWidgets ? "Ocultar widgets" : "Mostrar widgets"}
      </button>

      <button
        className={`side-item${view === "settings" ? " active" : ""}`}
        onClick={() => onViewChange("settings")}
      >
        <Icon>
          <path d="M4 6h8M18 6h2M4 12h2M12 12h8M4 18h10M20 18h0" />
          <circle cx="15" cy="6" r="2" />
          <circle cx="9" cy="12" r="2" />
          <circle cx="17" cy="18" r="2" />
        </Icon>
        Definições
      </button>
    </aside>
  );
}

export default Sidebar;