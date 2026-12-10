import { useCallback, useEffect, useState } from "react";

import { deleteMemory, fetchMemories } from "../services/api";
import { describeFailure } from "../utils/errors";
import type { MemoryItem } from "../types";

// Identificador único de uma memória (categoria + chave)
export function memoryId(item: MemoryItem): string {
  return `${item.category}::${item.key}`;
}

export function useMemories() {
  // null = ainda a carregar
  const [items, setItems] = useState<MemoryItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  // Carrega a lista (e volta a carregar quando "attempt" muda)
  useEffect(() => {
    let active = true;

    fetchMemories()
      .then((data) => {
        if (active) {
          setItems(data);
          setError(null);
        }
      })
      .catch((reason: unknown) => {
        if (active) {
          setError(describeFailure(reason));
        }
      });

    return () => {
      active = false;
    };
  }, [attempt]);

  const refresh = useCallback(() => {
    setItems(null);
    setError(null);
    setActionError(null);
    setAttempt((value) => value + 1);
  }, []);

  const remove = useCallback(async (item: MemoryItem) => {
    const id = memoryId(item);

    setBusyId(id);
    setActionError(null);

    try {
      await deleteMemory(item.category, item.key);

      // O servidor confirmou: tira da lista sem recarregar tudo
      setItems((prev) =>
        prev ? prev.filter((entry) => memoryId(entry) !== id) : prev,
      );
    } catch (reason) {
      setActionError(describeFailure(reason));
    } finally {
      setBusyId(null);
    }
  }, []);

  return { items, error, actionError, busyId, refresh, remove };
}