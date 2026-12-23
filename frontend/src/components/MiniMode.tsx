import { useEffect, useState, type ReactNode } from "react";

import "./MiniMode.css";
import { desktop } from "../desktop";
import type { OrbState } from "../types";

type MiniModeProps = {
  state: OrbState;
  onExpand: () => void;
  children: ReactNode;
};

// Orbe sempre visível + painel compacto. O painel só se esconde (não é
// desmontado), por isso o texto escrito e os anexos não se perdem.
function MiniMode({ state, onExpand, children }: MiniModeProps) {
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
        desktop?.hide();
      }
    };

    window.addEventListener("keydown", onKey);

    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <>
      <div
        className={`mini-panel${desktop ? " in-app" : ""}`}
        hidden={!desktop && !open}
      >
        <div className="mini-head">
          <span>JARVIS</span>
          <button type="button" className="memory-btn" onClick={onExpand}>
            Expandir
          </button>
          <button
            type="button"
            className="memory-btn"
            onClick={() => {
              setOpen(false);
              desktop?.hide();
            }}
          >
            Fechar
          </button>
        </div>
        {children}
      </div>

      {/* Na aplicação, a orbe é uma janela própria no ecrã */}
      {!desktop && (
        <button
          type="button"
          className={`mini-orb ${state}`}
          aria-expanded={open}
          aria-label={open ? "Fechar o painel" : "Abrir o painel do JARVIS"}
          onClick={() => setOpen((value) => !value)}
        />
      )}
    </>
  );
}

export default MiniMode;
