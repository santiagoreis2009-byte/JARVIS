import { useCallback, useEffect, useState } from "react";

import { fetchKnowledgeGraph, fetchKnowledgeNote } from "../services/knowledge";
import { describeFailure } from "../utils/errors";
import type { KnowledgeGraph, KnowledgeNote } from "../types";

// O grafo do cofre. Ao atualizar, o grafo antigo fica no ecrã até
// chegar o novo (a câmara não salta).
export function useKnowledgeGraph() {
  // null = ainda a carregar
  const [graph, setGraph] = useState<KnowledgeGraph | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    fetchKnowledgeGraph(controller.signal)
      .then((data) => {
        setGraph(data);
        setError(null);
        setRefreshing(false);
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return;

        setError(describeFailure(reason));
        setRefreshing(false);
      });

    return () => controller.abort();
  }, [attempt]);

  const refresh = useCallback(() => {
    setError(null);
    setRefreshing(true);
    setAttempt((value) => value + 1);
  }, []);

  return { graph, error, refreshing, refresh };
}

type NoteState = {
  title: string;
  note: KnowledgeNote | null;
  error: string | null;
};

// A nota aberta no painel. Muda quando muda o título.
export function useKnowledgeNote(title: string | null) {
  const [state, setState] = useState<NoteState | null>(null);

  useEffect(() => {
    if (!title) return;

    const controller = new AbortController();

    fetchKnowledgeNote(title, controller.signal)
      .then((note) => setState({ title, note, error: null }))
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return;

        setState({ title, note: null, error: describeFailure(reason) });
      });

    return () => controller.abort();
  }, [title]);

  // Só vale o que foi pedido para este título
  const current = title !== null && state?.title === title ? state : null;

  return {
    note: current?.note ?? null,
    error: current?.error ?? null,
    loading: title !== null && current === null,
  };
}
