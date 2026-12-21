import { useCallback, useEffect, useRef, useState } from "react";
import { transcribeAudio } from "../services/voice";

export type RecorderState = "idle" | "listening" | "transcribing";

// Afinação da deteção de voz
const TICK_MS = 100;
const VOICE_THRESHOLD = 0.02; // volume mínimo para contar como voz (0 a 1)
const MIN_VOICE_MS = 200; // voz seguida precisa para contar como fala
const SILENCE_MS = 1400; // silêncio depois da fala para parar sozinho
const NO_SPEECH_MS = 7000; // sem ninguém a falar: desiste
const MAX_MS = 30000; // gravação máxima

type Options = {
  // Chamado com o que foi dito
  onText: (text: string) => void;
  // Chamado quando o microfone abre (para calar o JARVIS)
  onStart?: () => void;
  onError?: (message: string) => void;
};

type Session = {
  stream: MediaStream;
  recorder: MediaRecorder;
  context: AudioContext;
  timer: number;
  abort: AbortController;
  send: boolean;
  closed: boolean;
};

function pickMime(): string | undefined {
  const options = [
    "audio/webm;codecs=opus",
    "audio/webm",
    "audio/ogg;codecs=opus",
    "audio/mp4",
  ];

  return options.find((type) => MediaRecorder.isTypeSupported(type));
}

export function useRecorder({ onText, onStart, onError }: Options) {
  const [state, setState] = useState<RecorderState>("idle");
  const [level, setLevel] = useState(0);

  const session = useRef<Session | null>(null);
  const callbacks = useRef({ onText, onStart, onError });

  useEffect(() => {
    callbacks.current = { onText, onStart, onError };
  }, [onText, onStart, onError]);

  const release = useCallback((current: Session) => {
    window.clearInterval(current.timer);

    current.stream.getTracks().forEach((track) => track.stop());

    current.context.close().catch(() => {
      // Já estava fechado
    });
  }, []);

  // Pára a gravação. send=true envia o que foi gravado; false deita fora.
  const finish = useCallback((send: boolean) => {
    const current = session.current;

    if (!current || current.closed) return;

    current.closed = true;
    current.send = send;

    window.clearInterval(current.timer);

    if (current.recorder.state !== "inactive") {
      current.recorder.stop();
    }
  }, []);

  const start = useCallback(async () => {
    if (session.current) return;

    if (
      !navigator.mediaDevices?.getUserMedia ||
      typeof MediaRecorder === "undefined"
    ) {
      callbacks.current.onError?.(
        "Este browser não consegue gravar áudio.",
      );
      return;
    }

    let stream: MediaStream;

    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          // Desligado: a supressão de ruído do browser apaga sons fracos,
          // como o "s" final de "boas", e o modelo ouve outra palavra
          noiseSuppression: false,
          autoGainControl: true,
          channelCount: 1,
        },
      });
    } catch {
      callbacks.current.onError?.(
        "Sem acesso ao microfone. Permite-o no browser.",
      );
      return;
    }

    callbacks.current.onStart?.();

    const mime = pickMime();
    // Mais qualidade de áudio (o valor por omissão é baixo para voz)
    const recorder = new MediaRecorder(
      stream,
      mime
        ? { mimeType: mime, audioBitsPerSecond: 96000 }
        : { audioBitsPerSecond: 96000 },
    );
    const chunks: Blob[] = [];

    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) {
        chunks.push(event.data);
      }
    };

    // Medidor de volume: serve para o círculo pulsar e para saber
    // quando a pessoa acabou de falar
    const context = new AudioContext();
    const analyser = context.createAnalyser();

    analyser.fftSize = 1024;
    context.createMediaStreamSource(stream).connect(analyser);

    const samples = new Uint8Array(analyser.fftSize);
    const startedAt = performance.now();

    let voicedMs = 0;
    let heardSpeech = false;
    let lastVoice = startedAt;

    const timer = window.setInterval(() => {
      analyser.getByteTimeDomainData(samples);

      let sum = 0;

      for (const sample of samples) {
        const value = (sample - 128) / 128;
        sum += value * value;
      }

      const volume = Math.sqrt(sum / samples.length);
      const now = performance.now();

      setLevel(Math.min(1, volume * 6));

      if (volume > VOICE_THRESHOLD) {
        voicedMs += TICK_MS;
        lastVoice = now;

        if (voicedMs >= MIN_VOICE_MS) {
          heardSpeech = true;
        }
      } else {
        voicedMs = 0;
      }

      if (heardSpeech && now - lastVoice > SILENCE_MS) {
        finish(true);
      } else if (!heardSpeech && now - startedAt > NO_SPEECH_MS) {
        callbacks.current.onError?.("Não ouvi ninguém a falar.");
        finish(false);
      } else if (now - startedAt > MAX_MS) {
        finish(heardSpeech);
      }
    }, TICK_MS);

    const current: Session = {
      stream,
      recorder,
      context,
      timer,
      abort: new AbortController(),
      send: true,
      closed: false,
    };

    session.current = current;

    recorder.onstop = async () => {
      release(current);
      setLevel(0);

      if (!current.send || chunks.length === 0) {
        session.current = null;
        setState("idle");
        return;
      }

      setState("transcribing");

      try {
        const text = await transcribeAudio(
          new Blob(chunks, { type: recorder.mimeType || "audio/webm" }),
          current.abort.signal,
        );

        if (text) {
          callbacks.current.onText(text);
        } else {
          callbacks.current.onError?.("Não percebi. Tenta outra vez.");
        }
      } catch (error) {
        if (!current.abort.signal.aborted) {
          callbacks.current.onError?.(
            error instanceof Error
              ? error.message
              : "Não consegui transcrever o áudio.",
          );
        }
      } finally {
        session.current = null;
        setState("idle");
      }
    };

    recorder.start();
    setState("listening");
  }, [finish, release]);

  // Clique no microfone: abre, ou pára e envia
  const toggle = useCallback(() => {
    if (session.current) {
      finish(true);
    } else {
      void start();
    }
  }, [finish, start]);

  // Cancela tudo (por exemplo ao sair do ecrã)
  const cancel = useCallback(() => {
    const current = session.current;

    if (!current) return;

    current.abort.abort();

    if (current.closed) {
      return;
    }

    finish(false);
  }, [finish]);

  useEffect(() => cancel, [cancel]);

  return { state, level, toggle, cancel };
}