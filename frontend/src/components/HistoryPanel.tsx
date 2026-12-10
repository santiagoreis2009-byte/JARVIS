import { useState } from "react";

import "./MemoryPanel.css";
import "./HistoryPanel.css";
import { useConversations } from "../hooks/useConversations";
import { describeFailure } from "../utils/errors";
import { formatWhen } from "../utils/format";
import type { ConversationSummary } from "../types";

type HistoryPanelProps = {
  // O JARVIS está a responder: não se abre nem se apaga nada
  disabled: boolean;
  onOpen: (id: string) => Promise<void>;
  // Foi apagada a conversa que estava aberta
  onDeletedActive: () => void;
};

function TrashIcon() {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M4 7h16" />
      <path d="M9 7V4h6v3" />
      <path d="M6 7l1 13h10l1-13" />
      <path d="M10 11v6M14 11v6" />
    </svg>
  );
}

function HistoryPanel({
  disabled,
  onOpen,
  onDeletedActive,
}: HistoryPanelProps) {
  const { items, active, error, actionError, busyId, refresh, remove } =
    useConversations();

  // Conversa à espera de confirmação para ser apagada
  const [confirming, setConfirming] = useState<string | null>(null);

  // Conversa que está a ser aberta
  const [openingId, setOpeningId] = useState<string | null>(null);
  const [openError, setOpenError] = useState<string | null>(null);

  const loading = items === null && error === null;

  let subtitle = "A carregar…";

  if (items) {
    subtitle =
      items.length === 1
        ? "1 conversa guardada"
        : `${items.length} conversas guardadas`;
  } else if (error) {
    subtitle = "Não foi possível carregar";
  }

  async function open(item: ConversationSummary) {
    setOpeningId(item.id);
    setOpenError(null);

    try {
      await onOpen(item.id);
    } catch (reason) {
      setOpenError(describeFailure(reason));
      setOpeningId(null);
    }
  }

  async function confirmRemove(item: ConversationSummary) {
    const wasActive = await remove(item);

    setConfirming(null);

    if (wasActive) {
      onDeletedActive();
    }
  }

  const alert = openError ?? actionError;

  return (
    <section className="memory-view">
      <div className="memory-inner">
        <div className="memory-head">
          <div>
            <h2 className="memory-title">Histórico</h2>
            <p className="memory-sub">{subtitle}</p>
          </div>

          <button
            className="ghost-button"
            onClick={refresh}
            disabled={loading}
          >
            Atualizar
          </button>
        </div>

        {alert && (
          <p className="memory-alert" role="alert">
            {alert}
          </p>
        )}

        <div className="memory-body">
          {loading && (
            <div className="memory-skeleton" aria-hidden="true">
              <span />
              <span />
              <span />
            </div>
          )}

          {error && (
            <div className="memory-state">
              <p>Não consegui carregar o histórico.</p>
              <p className="memory-state-detail">{error}</p>

              <button className="ghost-button" onClick={refresh}>
                Tentar outra vez
              </button>
            </div>
          )}

          {items && items.length === 0 && (
            <div className="memory-state">
              <p>Ainda não há conversas guardadas.</p>

              <p className="memory-state-detail">
                Começa uma conversa e ela aparece aqui.
              </p>
            </div>
          )}

          {items && items.length > 0 && (
            <ul className="history-list">
              {items.map((item) => {
                const asking = confirming === item.id;
                const busy = busyId === item.id;

                return (
                  <li
                    key={item.id}
                    className={`history-item${
                      item.id === active ? " active" : ""
                    }`}
                  >
                    <button
                      className="history-open"
                      disabled={disabled || openingId !== null || asking}
                      onClick={() => open(item)}
                    >
                      <span className="history-title">{item.title}</span>

                      <span className="history-meta">
                        <span>
                          {item.turns === 1
                            ? "1 pergunta"
                            : `${item.turns} perguntas`}
                        </span>

                        <span>{formatWhen(item.updatedAt)}</span>

                        {item.id === active && (
                          <span className="history-badge">Em curso</span>
                        )}
                      </span>
                    </button>

                    {asking ? (
                      <span className="memory-confirm">
                        <span>Apagar?</span>

                        <button
                          className="memory-btn danger"
                          disabled={busy}
                          onClick={() => confirmRemove(item)}
                        >
                          Sim
                        </button>

                        <button
                          className="memory-btn"
                          disabled={busy}
                          onClick={() => setConfirming(null)}
                        >
                          Não
                        </button>
                      </span>
                    ) : (
                      <button
                        className="memory-delete"
                        disabled={disabled || openingId !== null}
                        aria-label={`Apagar a conversa ${item.title}`}
                        onClick={() => setConfirming(item.id)}
                      >
                        <TrashIcon />
                      </button>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <p className="memory-note">
          As conversas ficam guardadas neste computador. Apagar uma conversa
          não apaga as memórias que o JARVIS guardou sobre ti.
        </p>
      </div>
    </section>
  );
}

export default HistoryPanel;