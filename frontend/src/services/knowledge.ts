import { API_URL } from "./api";
import type { KnowledgeGraph, KnowledgeNote } from "../types";

// O backend explica os erros em "detail"
async function failure(response: Response): Promise<Error> {
  try {
    const data = (await response.json()) as { detail?: unknown };

    if (typeof data.detail === "string") {
      return new Error(data.detail);
    }
  } catch {
    // Sem corpo JSON: fica a mensagem genérica
  }

  return new Error(`Erro do servidor (${response.status})`);
}

// O cofre inteiro: notas e ligações
export async function fetchKnowledgeGraph(
  signal?: AbortSignal,
): Promise<KnowledgeGraph> {
  const response = await fetch(`${API_URL}/api/knowledge/graph`, { signal });

  if (!response.ok) {
    throw await failure(response);
  }

  return (await response.json()) as KnowledgeGraph;
}

// Uma nota, com o texto e as ligações nos dois sentidos
export async function fetchKnowledgeNote(
  title: string,
  signal?: AbortSignal,
): Promise<KnowledgeNote> {
  const query = new URLSearchParams({ title });

  const response = await fetch(`${API_URL}/api/knowledge/note?${query}`, {
    signal,
  });

  if (!response.ok) {
    throw await failure(response);
  }

  return (await response.json()) as KnowledgeNote;
}
