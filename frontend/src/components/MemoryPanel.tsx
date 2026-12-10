import { useState } from "react";

import "./MemoryPanel.css";
import { memoryId, useMemories } from "../hooks/useMemories";
import type { MemoryItem } from "../types";

function prettyKey(key: string): string {
  return key.replace(/_/g, " ");
}

function groupByCategory(items: MemoryItem[]): [string, MemoryItem[]][] {
  const groups = new Map<string, MemoryItem[]>();

  for (const item of items) {
    const list = groups.get(item.category);

    if (list) {
      list.push(item);
    } else {
      groups.set(item.category, [item]);
    }
  }

  return [...groups.entries()];
}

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

function MemoryPanel() {
  const { items, error, actionError, busyId, refresh, remove } =
    useMemories();

  // Memória à espera de confirmação para ser apagada
  const [confirming, setConfirming] = useState<string | null>(null);

  const groups = items ? groupByCategory(items) : [];
  const loading = items === null && error === null;

  let subtitle = "A carregar…";

  if (items) {
    subtitle =
      items.length === 1
        ? "1 informação guardada"
        : `${items.length} informações guardadas`;
  } else if (error) {
    subtitle = "Não foi possível carregar";
  }

  async function confirmRemove(item: MemoryItem) {
    await remove(item);
    setConfirming(null);
  }

  return (
    <section className="memory-view">
      <div className="memory-inner">
        <div className="memory-head">
          <div>
            <h2 className="memory-title">Memória</h2>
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

        {actionError && (
          <p className="memory-alert" role="alert">
            {actionError}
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
              <p>Não consegui carregar a memória.</p>
              <p className="memory-state-detail">{error}</p>

              <button className="ghost-button" onClick={refresh}>
                Tentar outra vez
              </button>
            </div>
          )}

          {items && items.length === 0 && (
            <div className="memory-state">
              <p>Ainda não tenho nada guardado sobre ti.</p>

              <p className="memory-state-detail">
                Diz-me, por exemplo,{" "}
                <span className="memory-example">
                  O meu animal favorito é cão
                </span>{" "}
                e eu guardo.
              </p>
            </div>
          )}

          {groups.map(([category, list]) => (
            <section key={category} className="memory-group">
              <h3 className="memory-group-title">
                <span>{category}</span>
                <span className="memory-count">{list.length}</span>
              </h3>

              <ul className="memory-list">
                {list.map((item) => {
                  const id = memoryId(item);
                  const asking = confirming === id;
                  const busy = busyId === id;

                  return (
                    <li key={id} className="memory-row">
                      <span className="memory-key" title={item.key}>
                        {prettyKey(item.key)}
                      </span>

                      <span className="memory-value">{item.value}</span>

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
                          aria-label={`Apagar ${prettyKey(item.key)}`}
                          onClick={() => setConfirming(id)}
                        >
                          <TrashIcon />
                        </button>
                      )}
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
        </div>

        <p className="memory-note">
          Apagar aqui remove a informação da base de dados. Na conversa
          atual o JARVIS ainda se pode lembrar dela: usa Nova conversa para
          a esquecer.
        </p>
      </div>
    </section>
  );
}

export default MemoryPanel;