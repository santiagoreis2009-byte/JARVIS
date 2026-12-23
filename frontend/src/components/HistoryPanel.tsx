import { useEffect, useState } from "react";

import "./MemoryPanel.css";
import "./HistoryPanel.css";
import { useConversations } from "../hooks/useConversations";
import { describeFailure } from "../utils/errors";
import { daysAgo, formatWhen } from "../utils/format";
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

function PencilIcon() {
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
      <path d="M4 20h4L19 9l-4-4L4 16z" />
      <path d="M13 7l4 4" />
    </svg>
  );
}

function PinIcon({ filled }: { filled: boolean }) {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill={filled ? "currentColor" : "none"}
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M8 4h8l-1 6 3 4H6l3-4z" />
      <path d="M12 14v6" />
    </svg>
  );
}

// Fixadas, Hoje, Ontem e Mais antigas (só os grupos com conversas).
// A lista já vem ordenada da mais recente para a mais antiga.
function groupConversations(items: ConversationSummary[]) {
  const groups = [
    { label: "Fixadas", items: [] as ConversationSummary[] },
    { label: "Hoje", items: [] as ConversationSummary[] },
    { label: "Ontem", items: [] as ConversationSummary[] },
    { label: "Mais antigas", items: [] as ConversationSummary[] },
  ];

  const sorted = [...items].sort((a, b) => b.updatedAt - a.updatedAt);

  for (const item of sorted) {
    const days = daysAgo(item.updatedAt);
    const index = item.pinned ? 0 : days <= 0 ? 1 : days === 1 ? 2 : 3;

    groups[index].items.push(item);
  }

  return groups.filter((group) => group.items.length > 0);
}

function HistoryPanel({
  disabled,
  onOpen,
  onDeletedActive,
}: HistoryPanelProps) {
  // O que está escrito na caixa e o que já foi pesquisado
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");

  // Espera que se pare de escrever antes de pesquisar
  useEffect(() => {
    const timer = setTimeout(() => setQuery(search.trim()), 250);

    return () => clearTimeout(timer);
  }, [search]);

  const {
    items,
    loadedQuery,
    active,
    error,
    actionError,
    busyId,
    refresh,
    remove,
    update,
  } = useConversations(query);

  // Conversa a que se está a mudar o nome
  const [renaming, setRenaming] = useState<{
    id: string;
    title: string;
  } | null>(null);

  // Conversa à espera de confirmação para ser apagada
  const [confirming, setConfirming] = useState<string | null>(null);

  // Conversa que está a ser aberta
  const [openingId, setOpeningId] = useState<string | null>(null);
  const [openError, setOpenError] = useState<string | null>(null);

  const loading = items === null && error === null;

  let subtitle = "A carregar…";

  if (items && loadedQuery) {
    subtitle =
      items.length === 1 ? "1 resultado" : `${items.length} resultados`;
  } else if (items) {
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

  async function saveName(item: ConversationSummary) {
    const title = renaming?.title.trim();

    if (!title || title === item.title) {
      setRenaming(null);
      return;
    }

    // Se falhar, o campo fica aberto com o que se escreveu
    if (await update(item, { title })) {
      setRenaming(null);
    }
  }

  const alert = openError ?? actionError;

  function renderItem(item: ConversationSummary) {
    const asking = confirming === item.id;
    const busy = busyId === item.id;
    const className = `history-item${item.id === active ? " active" : ""}`;

    if (renaming?.id === item.id) {
      return (
        <li key={item.id} className={className}>
          <input
            className="history-input history-rename"
            aria-label="Novo nome da conversa"
            value={renaming.title}
            maxLength={60}
            autoFocus
            onFocus={(event) => event.target.select()}
            onChange={(event) =>
              setRenaming({ id: item.id, title: event.target.value })
            }
            onKeyDown={(event) => {
              if (event.key === "Enter") saveName(item);
              if (event.key === "Escape") setRenaming(null);
            }}
          />

          <button
            className="memory-btn"
            disabled={busy || !renaming.title.trim()}
            onClick={() => saveName(item)}
          >
            Guardar
          </button>

          <button
            className="memory-btn"
            disabled={busy}
            onClick={() => setRenaming(null)}
          >
            Cancelar
          </button>
        </li>
      );
    }

    return (
      <li key={item.id} className={className}>
        <button
          className="history-open"
          disabled={disabled || openingId !== null || asking}
          onClick={() => open(item)}
        >
          <span className="history-title">{item.title}</span>

          {item.snippet && (
            <span className="history-snippet">{item.snippet}</span>
          )}

          <span className="history-meta">
            <span>
              {item.turns === 1 ? "1 pergunta" : `${item.turns} perguntas`}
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
          <>
            <button
              className={`history-action${item.pinned ? " pinned" : ""}`}
              disabled={busy}
              aria-pressed={item.pinned}
              aria-label={`Fixar a conversa ${item.title}`}
              title={item.pinned ? "Desafixar" : "Fixar no topo"}
              onClick={() => update(item, { pinned: !item.pinned })}
            >
              <PinIcon filled={item.pinned} />
            </button>

            <button
              className="history-action"
              disabled={busy}
              aria-label={`Mudar o nome da conversa ${item.title}`}
              title="Mudar o nome"
              onClick={() => setRenaming({ id: item.id, title: item.title })}
            >
              <PencilIcon />
            </button>

            <button
              className="memory-delete"
              disabled={disabled || openingId !== null}
              aria-label={`Apagar a conversa ${item.title}`}
              title="Apagar"
              onClick={() => setConfirming(item.id)}
            >
              <TrashIcon />
            </button>
          </>
        )}
      </li>
    );
  }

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

        <input
          type="search"
          className="history-input history-search"
          placeholder="Pesquisar por nome ou conteúdo…"
          aria-label="Pesquisar conversas"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />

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

          {items && items.length === 0 && !loadedQuery && (
            <div className="memory-state">
              <p>Ainda não há conversas guardadas.</p>

              <p className="memory-state-detail">
                Começa uma conversa e ela aparece aqui.
              </p>
            </div>
          )}

          {items && items.length === 0 && loadedQuery && (
            <div className="memory-state">
              <p>Nada encontrado para “{loadedQuery}”.</p>

              <p className="memory-state-detail">
                Experimenta outra palavra ou só parte dela.
              </p>
            </div>
          )}

          {items &&
            groupConversations(items).map((group) => (
              <div className="history-group" key={group.label}>
                <h3 className="history-group-title">{group.label}</h3>

                <ul className="history-list">
                  {group.items.map(renderItem)}
                </ul>
              </div>
            ))}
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