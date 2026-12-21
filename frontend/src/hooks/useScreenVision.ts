import { useCallback, useEffect, useRef, useState } from "react";

import {
  PerceptionApiError,
  analyzeScreen,
  sendScreenFrame,
  startScreenSession,
  stopScreenBeacon,
  stopScreenSession,
  type ScreenAnalysisResult,
  type ScreenSurface,
} from "../services/perception";

// Uma captura de 4 em 4 segundos, só enquanto o ecrã está partilhado
const FRAME_INTERVAL_MS = 4000;

// Mesmo limite do backend (lado maior da imagem)
const MAX_SIDE = 1280;

// Falhas seguidas ao enviar capturas antes de terminar a partilha
const MAX_FAILURES = 3;

export type ScreenPhase = "idle" | "requesting" | "active";

export type ScreenSource = {
  surface: ScreenSurface;
  label: string;
};

export type ScreenReport = ScreenAnalysisResult & {
  question: string;
};

export type ScreenVisionController = {
  phase: ScreenPhase;
  error: string | null;
  stream: MediaStream | null;
  source: ScreenSource | null;
  lastFrameAt: number | null;
  analyzing: boolean;
  report: ScreenReport | null;
  start: () => Promise<void>;
  stop: () => Promise<void>;
  analyze: (question: string) => Promise<void>;
};

function toSurface(value: string | undefined): ScreenSurface {
  return value === "monitor" || value === "window" || value === "browser"
    ? value
    : "unknown";
}

function describeError(cause: unknown): string {
  if (cause instanceof PerceptionApiError) {
    return cause.message;
  }

  if (cause instanceof TypeError) {
    return "Não consegui ligar ao backend do JARVIS.";
  }

  if (cause instanceof Error && cause.message) {
    return cause.message;
  }

  return "Ocorreu um erro inesperado.";
}

// Espera até o vídeo ter a primeira imagem
function waitForFrame(
  video: HTMLVideoElement,
  timeoutMs: number,
): Promise<boolean> {
  return new Promise((resolve) => {
    const started = performance.now();

    const check = () => {
      if (video.videoWidth > 0) {
        resolve(true);
        return;
      }

      if (performance.now() - started > timeoutMs) {
        resolve(false);
        return;
      }

      window.setTimeout(check, 100);
    };

    check();
  });
}

// Relógio das capturas. Um Worker não é abrandado pelo browser quando o
// separador do JARVIS está em segundo plano (e é aí que ele vai estar,
// enquanto olhas para outra janela). Se falhar, usa um temporizador normal.
function startTicker(callback: () => void, intervalMs: number): () => void {
  try {
    const url = URL.createObjectURL(
      new Blob([`setInterval(() => postMessage(0), ${intervalMs});`], {
        type: "text/javascript",
      }),
    );

    const worker = new Worker(url);

    worker.onmessage = callback;

    return () => {
      worker.terminate();
      URL.revokeObjectURL(url);
    };
  } catch {
    const id = window.setInterval(callback, intervalMs);

    return () => window.clearInterval(id);
  }
}

export function useScreenVision(): ScreenVisionController {
  const [phase, setPhase] = useState<ScreenPhase>("idle");
  const [error, setError] = useState<string | null>(null);
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [source, setSource] = useState<ScreenSource | null>(null);
  const [lastFrameAt, setLastFrameAt] = useState<number | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [report, setReport] = useState<ScreenReport | null>(null);

  const phaseRef = useRef<ScreenPhase>("idle");
  const streamRef = useRef<MediaStream | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const stopTickerRef = useRef<(() => void) | null>(null);
  const sendingRef = useRef(false);
  const analyzingRef = useRef(false);
  const failuresRef = useRef(0);

  // -------------------------------------------------------
  // Parar: termina a captura, apaga tudo e revoga no backend
  // -------------------------------------------------------

  const stopWith = useCallback(async (reason?: string) => {
    const hadSession = phaseRef.current !== "idle" || streamRef.current;

    stopTickerRef.current?.();
    stopTickerRef.current = null;

    const media = streamRef.current;
    streamRef.current = null;

    media?.getTracks().forEach((track) => track.stop());

    if (videoRef.current) {
      videoRef.current.srcObject = null;
      videoRef.current = null;
    }

    phaseRef.current = "idle";

    setPhase("idle");
    setStream(null);
    setSource(null);
    setLastFrameAt(null);
    setReport(null);

    if (reason) {
      setError(reason);
    }

    if (hadSession) {
      try {
        await stopScreenSession();
      } catch {
        // Backend inacessível: a autorização expira sozinha
      }
    }
  }, []);

  const stop = useCallback(() => stopWith(), [stopWith]);

  // -------------------------------------------------------
  // Capturar uma imagem do ecrã partilhado e enviá-la
  // -------------------------------------------------------

  const captureFrame = useCallback(async () => {
    const video = videoRef.current;

    if (!video || video.videoWidth === 0 || sendingRef.current) {
      return;
    }

    sendingRef.current = true;

    try {
      const scale = Math.min(
        1,
        MAX_SIDE / Math.max(video.videoWidth, video.videoHeight),
      );

      const width = Math.max(1, Math.round(video.videoWidth * scale));
      const height = Math.max(1, Math.round(video.videoHeight * scale));

      const canvas = canvasRef.current ?? document.createElement("canvas");

      canvasRef.current = canvas;
      canvas.width = width;
      canvas.height = height;

      const context = canvas.getContext("2d");

      if (!context) {
        throw new Error("O browser não permite capturar imagens do ecrã.");
      }

      context.drawImage(video, 0, 0, width, height);

      const blob = await new Promise<Blob | null>((resolve) =>
        canvas.toBlob(resolve, "image/png"),
      );

      if (!blob) {
        throw new Error("Não consegui criar a imagem da captura.");
      }

      await sendScreenFrame(blob);

      failuresRef.current = 0;
      setLastFrameAt(Date.now());
    } finally {
      sendingRef.current = false;
    }
  }, []);

  const tick = useCallback(async () => {
    try {
      await captureFrame();
    } catch (cause) {
      failuresRef.current += 1;

      const endedOnServer =
        cause instanceof PerceptionApiError && cause.status === 409;

      if (endedOnServer || failuresRef.current >= MAX_FAILURES) {
        await stopWith(
          endedOnServer
            ? "A autorização de partilha terminou no servidor."
            : "Perdi a ligação ao backend. A partilha do ecrã foi terminada.",
        );
      }
    }
  }, [captureFrame, stopWith]);

  // -------------------------------------------------------
  // Começar: o browser pede ao utilizador que escolha o que partilhar
  // -------------------------------------------------------

  const start = useCallback(async () => {
    if (phaseRef.current !== "idle") return;

    setError(null);

    if (!navigator.mediaDevices?.getDisplayMedia) {
      setError("Este browser não permite partilhar o ecrã.");
      return;
    }

    phaseRef.current = "requesting";
    setPhase("requesting");

    const giveUp = (message: string) => {
      phaseRef.current = "idle";
      setPhase("idle");
      setError(message);
    };

    let media: MediaStream;

    try {
      media = await navigator.mediaDevices.getDisplayMedia({
        video: { frameRate: { ideal: 5, max: 10 } },
        audio: false,
      });
    } catch (cause) {
      giveUp(
        cause instanceof DOMException && cause.name === "NotAllowedError"
          ? "A partilha do ecrã foi recusada ou cancelada."
          : "Não foi possível iniciar a partilha do ecrã.",
      );
      return;
    }

    const track = media.getVideoTracks()[0];

    if (!track) {
      media.getTracks().forEach((item) => item.stop());
      giveUp("O browser não devolveu nenhuma imagem do ecrã.");
      return;
    }

    const trackSettings = track.getSettings() as MediaTrackSettings & {
      displaySurface?: string;
    };

    const surface = toSurface(trackSettings.displaySurface);
    const label = track.label;

    try {
      await startScreenSession(surface, label);
    } catch (cause) {
      media.getTracks().forEach((item) => item.stop());
      giveUp(describeError(cause));
      return;
    }

    const video = document.createElement("video");

    video.muted = true;
    video.playsInline = true;
    video.srcObject = media;

    try {
      await video.play();
    } catch {
      // O primeiro quadro pode demorar: espera-se abaixo
    }

    await waitForFrame(video, 3000);

    streamRef.current = media;
    videoRef.current = video;
    failuresRef.current = 0;
    phaseRef.current = "active";

    setStream(media);
    setSource({ surface, label });
    setPhase("active");

    // O utilizador pode parar pelo botão do próprio browser
    track.addEventListener(
      "ended",
      () => {
        void stopWith();
      },
      { once: true },
    );

    stopTickerRef.current = startTicker(() => {
      void tick();
    }, FRAME_INTERVAL_MS);

    void tick();
  }, [stopWith, tick]);

  // -------------------------------------------------------
  // Analisar agora (botão do painel)
  // -------------------------------------------------------

  const analyze = useCallback(
    async (question: string) => {
      if (phaseRef.current !== "active") {
        setError("Ativa primeiro a partilha do ecrã.");
        return;
      }

      if (analyzingRef.current) return;

      analyzingRef.current = true;
      setAnalyzing(true);
      setError(null);

      const asked = question.trim();

      try {
        // Garante que a captura é a mais recente
        await captureFrame();

        const result = await analyzeScreen(asked);

        setReport({ ...result, question: asked });
      } catch (cause) {
        setError(describeError(cause));
      } finally {
        analyzingRef.current = false;
        setAnalyzing(false);
      }
    },
    [captureFrame],
  );

  // -------------------------------------------------------
  // Fechar a página ou sair do componente: termina tudo
  // -------------------------------------------------------

  useEffect(() => {
    const onPageHide = () => {
      if (streamRef.current) {
        stopScreenBeacon();
      }
    };

    window.addEventListener("pagehide", onPageHide);

    return () => {
      window.removeEventListener("pagehide", onPageHide);
      void stopWith();
    };
  }, [stopWith]);

  return {
    phase,
    error,
    stream,
    source,
    lastFrameAt,
    analyzing,
    report,
    start,
    stop,
    analyze,
  };
}