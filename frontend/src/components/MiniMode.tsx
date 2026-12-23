import { useEffect, useState, type ReactNode } from "react";

import "./MiniMode.css";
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
      if (event.key === "Escape") setOpen(false);
    };

    window.addEventListener("keydown", onKey);

    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <>
      <div className="mini-panel" hidden={!open}>
        <div className="mini-head">
          <span>JARVIS</span>
          <button type="button" className="memory-btn" onClick={onExpand}>
            Expandir
          </button>
          <button
            type="button"
            className="memory-btn"
            onClick={() => setOpen(false)}
          >
            Fechar
          </button>
        </div>
        {children}
      </div>

      <button
        type="button"
        className={`mini-orb ${state}`}
        aria-expanded={open}
        aria-label={open ? "Fechar o painel" : "Abrir o painel do JARVIS"}
        onClick={() => setOpen((value) => !value)}
      />
    </>
  );
}

export default MiniMode;
