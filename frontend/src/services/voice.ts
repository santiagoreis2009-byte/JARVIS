import { API_URL } from "./api";

export type VoiceStatus = {
  installed: boolean;
  loaded: boolean;
  loading: boolean;
  model: string;
  device: string;
  error: string | null;
};

export async function fetchVoiceStatus(): Promise<VoiceStatus | null> {
  try {
    const response = await fetch(`${API_URL}/api/voice/status`);

    if (!response.ok) {
      return null;
    }

    return (await response.json()) as VoiceStatus;
  } catch {
    return null;
  }
}

// Pede ao backend para ir carregando o modelo em segundo plano
export async function warmupVoice(): Promise<void> {
  try {
    await fetch(`${API_URL}/api/voice/warmup`, { method: "POST" });
  } catch {
    // Backend desligado: o estado já o mostra
  }
}

export async function transcribeAudio(
  audio: Blob,
  signal?: AbortSignal,
): Promise<string> {
  const response = await fetch(`${API_URL}/api/voice/transcribe`, {
    method: "POST",
    headers: { "Content-Type": audio.type || "audio/webm" },
    body: audio,
    signal,
  });

  if (!response.ok) {
    let detail = `Erro do servidor (${response.status})`;

    try {
      const data = (await response.json()) as { detail?: string };

      if (data.detail) {
        detail = data.detail;
      }
    } catch {
      // Sem corpo JSON: fica a mensagem genérica
    }

    throw new Error(detail);
  }

  const data = (await response.json()) as { text: string };

  return data.text.trim();
}