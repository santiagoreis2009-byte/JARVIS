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
// Acrescentos para frontend/src/services/voice.ts
// Cola isto no fim do ficheiro (o API_URL já lá está importado).

export type TtsStatus = {
  installed: boolean;
  engine: string;
  voice: string;
  loaded: boolean;
  loading: boolean;
  error: string | null;
};

export async function fetchTtsStatus(): Promise<TtsStatus | null> {
  try {
    const response = await fetch(`${API_URL}/api/voice/tts/status`);

    if (!response.ok) {
      return null;
    }

    return (await response.json()) as TtsStatus;
  } catch {
    return null;
  }
}

// Texto -> áudio (WAV ou MP3, conforme o motor do backend)
export async function synthesizeSpeech(
  text: string,
  rate: number,
  signal?: AbortSignal,
): Promise<Blob> {
  const response = await fetch(`${API_URL}/api/voice/tts`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, rate }),
    signal,
  });

  if (!response.ok) {
    throw new Error(`Erro da voz (${response.status})`);
  }

  return await response.blob();
}
