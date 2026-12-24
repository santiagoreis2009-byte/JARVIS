import { describeTool } from "../utils/tools";
import type {
  ChatEvent,
  ConversationSummary,
  LlmStatus,
  MemoryItem,
  Message,
  Sender,
  Step,
  SystemMetrics,
} from "../types";

export const API_URL = "http://127.0.0.1:8000";

export type ChatApiResponse = {
  response: string;
};

// Versão simples (resposta completa de uma vez)
export async function sendMessage(message: string): Promise<ChatApiResponse> {
  const response = await fetch(`${API_URL}/api/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      message,
    }),
  });

  if (!response.ok) {
    throw new Error(`Erro do servidor (${response.status})`);
  }

  return await response.json();
}

// Versão em streaming: chama onEvent para cada evento recebido.
// Resolve quando o servidor fecha a ligação.
export async function streamMessage(
  message: string,
  onEvent: (event: ChatEvent) => void,
  signal?: AbortSignal,
  regenerate = false,
  requestId?: string,
): Promise<void> {
  const response = await fetch(`${API_URL}/api/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      message,
      regenerate,
      request_id: requestId,
    }),
    signal,
  });

  if (!response.ok || !response.body) {
    throw new Error(`Erro do servidor (${response.status})`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();

  let buffer = "";
  let result = await reader.read();

  while (!result.done) {
    buffer += decoder.decode(result.value, { stream: true });

    // Cada evento termina com uma linha em branco
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";

    for (const block of blocks) {
      const line = block
        .split("\n")
        .find((candidate) => candidate.startsWith("data:"));

      if (!line) continue;

      let event: ChatEvent | null = null;

      try {
        event = JSON.parse(line.slice(5).trim()) as ChatEvent;
      } catch {
        // Ignora blocos inválidos
      }

      if (event) {
        onEvent(event);
      }
    }

    result = await reader.read();
  }
}

// Guarda o texto parcial antes de desligar o streaming.
// false: a resposta já não estava em curso.
export async function stopMessage(
  requestId: string,
  text: string,
): Promise<boolean> {
  const response = await fetch(`${API_URL}/api/chat/stop`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ request_id: requestId, text }),
    signal: AbortSignal.timeout(2000),
  });

  if (!response.ok) {
    throw new Error(`Erro do servidor (${response.status})`);
  }

  return (await response.json()).applied;
}

// ---------------------------------------------------------
// Conversa
// ---------------------------------------------------------

// Começa uma conversa nova no backend (a anterior fica no histórico)
export async function resetConversation(): Promise<void> {
  const response = await fetch(`${API_URL}/api/reset`, {
    method: "POST",
  });

  if (!response.ok) {
    throw new Error(`Erro do servidor (${response.status})`);
  }
}

// ---------------------------------------------------------
// Histórico de conversas
// ---------------------------------------------------------

type StoredStep = {
  id: string;
  name: string;
  arguments: Record<string, unknown>;
  ok: boolean;
};

type StoredMessage = {
  id: string;
  sender: Sender;
  text: string;
  time: number;
  steps?: StoredStep[];
  stopped?: boolean;
};

type StoredSummary = {
  id: string;
  title: string;
  updated_at: number;
  turns: number;
  pinned: boolean;
  snippet: string | null;
};

// Transforma uma mensagem guardada no formato do ecrã
function toMessage(stored: StoredMessage): Message {
  const steps = stored.steps?.map((step): Step => {
    const info = describeTool(step.name, step.arguments ?? {});

    return {
      id: step.id,
      name: step.name,
      runningLabel: info.runningLabel,
      doneLabel: info.doneLabel,
      detail: info.detail,
      status: step.ok ? "done" : "error",
    };
  });

  return {
    id: stored.id,
    sender: stored.sender,
    text: stored.text,
    time: stored.time,
    stopped: stored.stopped,
    steps,
  };
}

export async function fetchConversations(query = ""): Promise<{
  active: string | null;
  items: ConversationSummary[];
}> {
  const params = query ? `?${new URLSearchParams({ q: query })}` : "";
  const response = await fetch(`${API_URL}/api/conversations${params}`);

  if (!response.ok) {
    throw new Error(`Erro do servidor (${response.status})`);
  }

  const data = (await response.json()) as {
    active: string | null;
    items: StoredSummary[];
  };

  return {
    active: data.active,
    items: data.items.map((item) => ({
      id: item.id,
      title: item.title,
      updatedAt: item.updated_at,
      turns: item.turns,
      pinned: item.pinned,
      snippet: item.snippet,
    })),
  };
}

// Abre uma conversa guardada: o backend passa a usá-la como contexto
// e devolve as mensagens para mostrar no ecrã.
export async function loadConversation(id: string): Promise<Message[]> {
  const response = await fetch(
    `${API_URL}/api/conversations/${encodeURIComponent(id)}/open`,
    { method: "POST" },
  );

  if (response.status === 404) {
    throw new Error("Essa conversa já não existe. Atualiza a lista.");
  }

  if (!response.ok) {
    throw new Error(`Erro do servidor (${response.status})`);
  }

  const data = (await response.json()) as { messages: StoredMessage[] };

  return data.messages.map(toMessage);
}

// Muda o nome e/ou fixa uma conversa. Devolve como ficou.
export async function updateConversation(
  id: string,
  changes: { title?: string; pinned?: boolean },
): Promise<{ title: string; pinned: boolean }> {
  const response = await fetch(
    `${API_URL}/api/conversations/${encodeURIComponent(id)}`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(changes),
    },
  );

  if (response.status === 404) {
    throw new Error("Essa conversa já não existe. Atualiza a lista.");
  }

  if (!response.ok) {
    throw new Error(`Erro do servidor (${response.status})`);
  }

  return (await response.json()) as { title: string; pinned: boolean };
}

// Apaga uma conversa. Devolve true se era a conversa em curso.
export async function deleteConversation(id: string): Promise<boolean> {
  const response = await fetch(
    `${API_URL}/api/conversations/${encodeURIComponent(id)}`,
    { method: "DELETE" },
  );

  if (response.status === 404) {
    throw new Error("Essa conversa já não existe. Atualiza a lista.");
  }

  if (!response.ok) {
    throw new Error(`Erro do servidor (${response.status})`);
  }

  const data = (await response.json()) as { was_active: boolean };

  return data.was_active;
}

// ---------------------------------------------------------
// Memória
// ---------------------------------------------------------

export async function fetchMemories(): Promise<MemoryItem[]> {
  const response = await fetch(`${API_URL}/api/memory/items`);

  if (!response.ok) {
    throw new Error(`Erro do servidor (${response.status})`);
  }

  return (await response.json()) as MemoryItem[];
}

export async function deleteMemory(
  category: string,
  key: string,
): Promise<void> {
  const params = new URLSearchParams({ category, key });

  const response = await fetch(
    `${API_URL}/api/memory/items?${params.toString()}`,
    { method: "DELETE" },
  );

  if (response.status === 404) {
    throw new Error("Essa memória já não existe. Atualiza a lista.");
  }

  if (!response.ok) {
    throw new Error(`Erro do servidor (${response.status})`);
  }
}

// ---------------------------------------------------------
// Estado do backend e do modelo
// ---------------------------------------------------------

type StatusPayload = {
  reachable: boolean;
  model: string;
  model_available: boolean;
  vision_model?: string;
};

async function getJson<T>(
  path: string,
  timeoutMs: number,
): Promise<{ data: T; ms: number } | null> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutMs);
  const started = performance.now();

  try {
    const response = await fetch(`${API_URL}${path}`, {
      method: "GET",
      signal: controller.signal,
    });

    if (!response.ok) {
      return null;
    }

    const data = (await response.json()) as T;

    return { data, ms: Math.round(performance.now() - started) };
  } catch {
    return null;
  } finally {
    clearTimeout(timeout);
  }
}

export type BackendCheck = {
  // Latência do backend em ms (null se estiver inacessível)
  latency: number | null;
  llm: LlmStatus;
};

export async function checkBackend(): Promise<BackendCheck> {
  // A latência mede só o backend (/api/health responde na hora);
  // o estado do Ollama é pedido à parte, em paralelo.
  const [health, status] = await Promise.all([
    getJson<{ status: string }>("/api/health", 3000),
    getJson<StatusPayload>("/api/status", 5000),
  ]);

  if (!health) {
    return { latency: null, llm: { state: "checking", model: null } };
  }

  if (!status || !status.data.reachable) {
    return {
      latency: health.ms,
      llm: { state: "offline", model: status?.data.model ?? null },
    };
  }

  return {
    latency: health.ms,
    llm: {
      state: status.data.model_available ? "online" : "model_missing",
      model: status.data.model || null,
      visionModel: status.data.vision_model,
    },
  };
}

// Estado do computador (CPU, RAM, disco, GPU). Devolve null se falhar.
export async function fetchSystemMetrics(): Promise<SystemMetrics | null> {
  const result = await getJson<SystemMetrics>("/api/system", 4000);

  return result ? result.data : null;
}