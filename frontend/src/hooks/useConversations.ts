import { useCallback, useEffect, useState } from "react";

import {
  deleteConversation,
  fetchConversations,
  updateConversation,
} from "../services/api";
import { describeFailure } from "../utils/errors";
import type { ConversationSummary } from "../types";

export function useConversations(query = "") {
  // null = ainda a carregar
  const [items, setItems] = useState<ConversationSummary[] | null>(null);
  const [active, setActive] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  // Pesquisa a que a lista atual corresponde
  const [loadedQuery, setLoadedQuery] = useState("");

  // Carrega a lista (e volta a carregar quando "attempt" muda)
  useEffect(() => {
    let alive = true;

    fetchConversations(query)
      .then((data) => {
        if (alive) {
          setItems(data.items);
          setActive(data.active);
          setLoadedQuery(query);
          setError(null);
        }
      })
      .catch((reason: unknown) => {
        if (alive) {
          setError(describeFailure(reason));
        }
      });

    return () => {
      alive = false;
    };
  }, [attempt, query]);

  const refresh = useCallback(() => {
    setItems(null);
    setError(null);
    setActionError(null);
    setAttempt((value) => value + 1);
  }, []);

  // Devolve true se era a conversa em curso, false se não era,
  // e null se falhou.
  const remove = useCallback(
    async (item: ConversationSummary): Promise<boolean | null> => {
      setBusyId(item.id);
      setActionError(null);

      try {
        const wasActive = await deleteConversation(item.id);

        // O servidor confirmou: tira da lista sem recarregar tudo
        setItems((prev) =>
          prev ? prev.filter((entry) => entry.id !== item.id) : prev,
        );

        if (wasActive) {
          setActive(null);
        }

        return wasActive;
      } catch (reason) {
        setActionError(describeFailure(reason));

        return null;
      } finally {
        setBusyId(null);
      }
    },
    [],
  );

  // Muda o nome ou fixa. Devolve false se falhou.
  const update = useCallback(
    async (
      item: ConversationSummary,
      changes: { title?: string; pinned?: boolean },
    ): Promise<boolean> => {
      setBusyId(item.id);
      setActionError(null);

      try {
        const saved = await updateConversation(item.id, changes);

        setItems((prev) =>
          prev
            ? prev.map((entry) =>
                entry.id === item.id ? { ...entry, ...saved } : entry,
              )
            : prev,
        );

        return true;
      } catch (reason) {
        setActionError(describeFailure(reason));

        return false;
      } finally {
        setBusyId(null);
      }
    },
    [],
  );

  return {
    items,
    loadedQuery,
    active,
    error,
    actionError,
    busyId,
    refresh,
    remove,
    update,
  };
}