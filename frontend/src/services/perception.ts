import { API_URL } from "./api";

export type ScreenSurface = "monitor" | "window" | "browser" | "unknown";

export type ScreenAnalysisResult = {
  text: string;
  model: string;
  surface_label: string;
  frame_age_seconds: number;
  elapsed_seconds: number;
  width: number;
  height: number;
};

export class PerceptionApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "PerceptionApiError";
    this.status = status;
  }
}

// Lê a mensagem de erro que o backend envia ({ "detail": "..." })
async function fail(response: Response): Promise<never> {
  let detail = `Erro do servidor (${response.status})`;

  try {
    const data = (await response.json()) as { detail?: unknown };

    if (typeof data.detail === "string" && data.detail) {
      detail = data.detail;
    }
  } catch {
    // Resposta sem JSON: fica a mensagem genérica
  }

  throw new PerceptionApiError(detail, response.status);
}

const BASE = `${API_URL}/api/perception`;

// O utilizador autorizou a partilha no browser: avisa o backend
export async function startScreenSession(
  surface: ScreenSurface,
  label: string,
): Promise<void> {
  const response = await fetch(`${BASE}/screen/start`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ surface, label }),
  });

  if (!response.ok) {
    await fail(response);
  }
}

// Revoga a autorização e apaga a captura guardada no backend
export async function stopScreenSession(): Promise<void> {
  const response = await fetch(`${BASE}/screen/stop`, { method: "POST" });

  if (!response.ok) {
    await fail(response);
  }
}

// Usado quando a página fecha: o pedido segue mesmo sem esperar resposta
export function stopScreenBeacon(): void {
  try {
    navigator.sendBeacon?.(`${BASE}/screen/stop`);
  } catch {
    // Se falhar, a autorização expira sozinha no backend
  }
}

// Envia uma captura (PNG em bruto)
export async function sendScreenFrame(frame: Blob): Promise<void> {
  const response = await fetch(`${BASE}/screen/frame`, {
    method: "POST",
    headers: { "Content-Type": "image/png" },
    body: frame,
  });

  if (!response.ok) {
    await fail(response);
  }
}

export async function analyzeScreen(
  question: string,
): Promise<ScreenAnalysisResult> {
  const response = await fetch(`${BASE}/screen/analyze`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });

  if (!response.ok) {
    await fail(response);
  }

  return (await response.json()) as ScreenAnalysisResult;
}