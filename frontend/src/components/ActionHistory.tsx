import { useCallback, useEffect, useState } from "react";

import "./ActionHistory.css";
import ToolIcon from "./ToolIcon";
import { clearActions, fetchActions } from "../services/actions";
import { formatDuration } from "../utils/duration";
import { describeTool } from "../utils/tools";
import type { ActionRecord } from "../types";

const REFRESH_MS = 3000;

const STATUS_TEXT: Record<ActionRecord["status"], string> = {
  running: "Em curso",
  done: "Concluída",
  error: "Falhou",
  interrupted: "Interrompida",
};

function formatWhen(seconds: number): string {
  return new Date(seconds * 1000).toLocaleString("pt-PT", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function ActionHistory() {
  const [actions, setActions] = useState<ActionRecord[] | null>(null);
  const [error, setError] = useState("");
  const [onlyFailed, setOnlyFailed] = useState(false);
  const [confirming, setConfirming] = useState(false);

  const load = useCallback(() => {
    fetchActions()
      .then((items) => {
        setActions(items);
        setError("");
      })
      .catch(() => {
        setError("Não consegui ler o histórico. Confirma que o backend está ligado.");
      });
  }, []);

  useEffect(() => {
    load();

    const timer = window.setInterval(load, REFRESH_MS);

    return () => window.clearInterval(timer);
  }, [load]);

  // Apagar pede um segundo clique
  async function clear() {
    if (!confirming) {
      setConfirming(true);
      return;
    }

    setConfirming(false);

    try {
      await clearActions();
      load();
    } catch {
      setError("Não consegui apagar o histórico.");
    }
  }

  const visible = (actions ?? []).filter(
    (action) =>
      !onlyFailed ||
      action.status === "error" ||
      action.status === "interrupted",
  );

  return (
    <section className="actions-view">
      <header className="actions-header">
        <h2>Atividade</h2>

        <button
          type="button"
          className="ghost-button"
          aria-pressed={onlyFailed}
          onClick={() => setOnlyFailed((value) => !value)}
        >
          {onlyFailed ? "Ver todas" : "Ver só falhas"}
        </button>

        <button
          type="button"
          className="ghost-button"
          disabled={!actions?.length}
          onClick={clear}
          onBlur={() => setConfirming(false)}
        >
          {confirming ? "Confirmar: apagar tudo" : "Limpar histórico"}
        </button>
      </header>

      {error && <p className="actions-note" role="alert">{error}</p>}

      {!error && actions !== null && visible.length === 0 && (
        <p className="actions-note">
          {onlyFailed
            ? "Nenhuma ação falhou."
            : "Ainda não há ações. Pede, por exemplo, para pesquisar na Internet."}
        </p>
      )}

      <ol className="actions-list">
        {visible.map((action) => {
          const info = describeTool(action.name, action.arguments);

          return (
            <li key={action.id} className={`action-item ${action.status}`}>
              <details>
                <summary>
                  <ToolIcon name={action.name} />

                  <span className="action-text">
                    <span>
                      {action.status === "running"
                        ? `${info.runningLabel}…`
                        : info.doneLabel}
                    </span>
                    {info.detail && <small>{info.detail}</small>}
                  </span>

                  <span className="action-meta">
                    <span className="action-status">
                      {STATUS_TEXT[action.status]}
                    </span>
                    <small>{formatWhen(action.started_at)}</small>
                  </span>
                </summary>

                <div className="action-body">
                  <p>
                    {action.model && `Modelo: ${action.model}. `}
                    {action.finished_at !== null &&
                      `Duração: ${formatDuration(
                        (action.finished_at - action.started_at) * 1000,
                      )}.`}
                  </p>

                  <pre>{action.result || "Sem resultado registado."}</pre>
                </div>
              </details>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

export default ActionHistory;
