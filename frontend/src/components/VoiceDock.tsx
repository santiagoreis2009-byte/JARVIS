import { useCallback, useEffect, useRef, useState } from "react";
import { useRecorder } from "../hooks/useRecorder";
import { useSpeaker, useVoices } from "../hooks/useSpeaker";
import { useVoiceFx } from "../hooks/useVoiceFx";
import {
  fetchTtsStatus,
  fetchVoiceStatus,
  warmupVoice,
} from "../services/voice";
import type { TtsStatus, VoiceStatus } from "../services/voice";
import type { Message } from "../types";
import type { VoiceActivity } from "../voice/activity";
import {
  DEFAULT_RATE,
  isNaturalVoice,
  isSpeechSupported,
  pickVoice,
  speakSample,
} from "../voice/speech";
import "./VoiceDock.css";
import "./VoiceFx.css";

type VoiceDockProps = {
  messages: Message[];
  isLoading: boolean;
  onSend: (text: string) => void;
  // Avisa o ecrã do que a voz está a fazer (a orbe reage a isto)
  onActivity?: (activity: VoiceActivity) => void;
};

const SPEAK_KEY = "jarvis.voice.speak";
const VOICE_KEY = "jarvis.voice.uri";
const RATE_KEY = "jarvis.voice.rate";

const MIN_RATE = 0.7;
const MAX_RATE = 1.5;

const TEST_PHRASE = "Boas, Sr. Reis! Como posso ajudar-te hoje?";

function readStored(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeStored(key: string, value: string) {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    // Sem armazenamento: a escolha só vale até recarregar
  }
}

function readRate(): number {
  const saved = parseFloat(readStored(RATE_KEY) ?? "");

  if (!Number.isFinite(saved)) return DEFAULT_RATE;

  return Math.min(MAX_RATE, Math.max(MIN_RATE, saved));
}

// pt-PT primeiro, depois as vozes naturais
function voiceRank(voice: SpeechSynthesisVoice): number {
  const lang = voice.lang.toLowerCase().replace("_", "-");

  return (lang.startsWith("pt-pt") ? 0 : 2) + (isNaturalVoice(voice) ? 0 : 1);
}

function VoiceDock({
  messages,
  isLoading,
  onSend,
  onActivity,
}: VoiceDockProps) {
  const [speakOn, setSpeakOn] = useState(
    () => readStored(SPEAK_KEY) !== "off",
  );
  const [voiceURI, setVoiceURI] = useState(
    () => readStored(VOICE_KEY) ?? "",
  );
  const [rate, setRate] = useState(readRate);
  const [open, setOpen] = useState(false);
  const [backend, setBackend] = useState<VoiceStatus | null>(null);
  const [tts, setTts] = useState<TtsStatus | null>(null);
  const [error, setError] = useState("");

  const voices = useVoices();
  const [checked, setChecked] = useState(false);

  // O que foi dito ao microfone e ainda espera resposta
  const spokenText = useRef<string | null>(null);

  const wasSpoken = useCallback((question: string) => {
    const spoken = spokenText.current === question;

    spokenText.current = null;

    return spoken;
  }, []);

  const speaker = useSpeaker(messages, speakOn, voiceURI, rate, wasSpoken);

  // Vê se o reconhecimento de voz está pronto. Enquanto não estiver
  // (backend ainda a arrancar, modelo a carregar), volta a perguntar.
  useEffect(() => {
    let alive = true;
    let timer = 0;
    let askedTts = false;

    async function check() {
      const status = await fetchVoiceStatus();

      if (!alive) return;

      setBackend(status);
      setChecked(true);

      if (status?.installed && !status.loaded) {
        void warmupVoice();
      }

      // A voz do JARVIS vem do backend (se estiver instalada)
      if (status && !askedTts) {
        askedTts = true;

        fetchTtsStatus().then((result) => {
          if (alive) setTts(result);
        });
      }

      if (!status?.installed || !status.loaded) {
        timer = window.setTimeout(check, 4000);
      }
    }

    void check();

    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, []);

  const serverVoice = tts?.installed === true;

  const handleText = useCallback(
    (text: string) => {
      setError("");
      spokenText.current = text.trim();
      onSend(text);
    },
    [onSend],
  );

  const handleError = useCallback((message: string) => setError(message), []);

  const { stop: stopSpeaking } = speaker;

  const recorder = useRecorder({
    onText: handleText,
    onStart: stopSpeaking,
    onError: handleError,
  });

  let activity: VoiceActivity = "idle";

  if (recorder.state === "listening") {
    activity = "listening";
  } else if (recorder.state === "transcribing") {
    activity = "transcribing";
  } else if (speaker.speaking) {
    activity = "speaking";
  }

  useEffect(() => {
    onActivity?.(activity);
  }, [activity, onActivity]);

  useVoiceFx(activity, recorder.level);

  const ready = backend?.installed === true;

  let micTitle = "Falar com o JARVIS";

  if (backend === null) {
    micTitle = "Backend indisponível";
  } else if (!backend.installed) {
    micTitle = "Falta instalar: pip install faster-whisper";
  } else if (recorder.state === "listening") {
    micTitle = "A ouvir… clica para enviar";
  }

  let label = "";

  if (error) {
    label = error;
  } else if (recorder.state === "listening") {
    label = "A ouvir…";
  } else if (recorder.state === "transcribing") {
    label = "A transcrever…";
  } else if (speaker.speaking) {
    label = "A falar…";
  } else if (checked && backend === null) {
    label = "Voz: backend desligado";
  } else if (backend?.installed && !backend.loaded) {
    label = backend.loading
      ? "A carregar o modelo de voz…"
      : "Modelo de voz por carregar";
  } else if (backend && !backend.installed) {
    label = "Voz: instala o faster-whisper";
  }

  const ptVoices = voices.filter((voice) =>
    voice.lang.toLowerCase().startsWith("pt"),
  );
  const listed = [...(ptVoices.length > 0 ? ptVoices : voices)].sort(
    (a, b) => voiceRank(a) - voiceRank(b) || a.name.localeCompare(b.name),
  );
  const current = pickVoice(voices, voiceURI);
  const hasNatural = listed.some(isNaturalVoice);

  function chooseVoice(uri: string) {
    setVoiceURI(uri);
    writeStored(VOICE_KEY, uri);

    // Ouve-se logo a voz escolhida
    speakSample({ voiceURI: uri, rate }, TEST_PHRASE);
  }

  function chooseRate(value: number) {
    setRate(value);
    writeStored(RATE_KEY, String(value));
  }

  function toggleSpeak() {
    const next = !speakOn;

    setSpeakOn(next);
    writeStored(SPEAK_KEY, next ? "on" : "off");

    if (!next) {
      speaker.stop();
    }
  }

  const micDisabled =
    !ready || isLoading || recorder.state === "transcribing";

  return (
    <div className="voice-dock">
      {open && (
        <div className="voice-panel">
          {serverVoice ? (
            <div className="voice-field">
              <span>Voz do JARVIS</span>
              <span>
                {tts?.voice} · {tts?.engine === "edge" ? "online" : "local"}
              </span>
            </div>
          ) : (
          <label className="voice-field">
            <span>Voz do JARVIS</span>

            <select
              value={current?.voiceURI ?? ""}
              onChange={(event) => chooseVoice(event.target.value)}
              disabled={listed.length === 0}
            >
              {listed.length === 0 && <option value="">Sem vozes</option>}

              {listed.map((voice) => (
                <option key={voice.voiceURI} value={voice.voiceURI}>
                  {voice.name}
                  {isNaturalVoice(voice) ? " · natural" : ""} ({voice.lang})
                </option>
              ))}
            </select>
          </label>
          )}

          <label className="voice-field">
            <span>Velocidade: {rate.toFixed(2)}×</span>

            <input
              type="range"
              min={MIN_RATE}
              max={MAX_RATE}
              step={0.05}
              value={rate}
              onChange={(event) => chooseRate(Number(event.target.value))}
            />
          </label>

          {!serverVoice && tts !== null && tts.error && (
            <span className="voice-field">
              <span>Voz do servidor: {tts.error}</span>
            </span>
          )}

          {!serverVoice && listed.length > 0 && !hasNatural && (
            <span className="voice-field">
              <span>
                Sem vozes naturais neste navegador. No Microsoft Edge há
                vozes portuguesas bem melhores (Duarte, Raquel).
              </span>
            </span>
          )}

          <button
            type="button"
            className="voice-test"
            onClick={() => speaker.say(TEST_PHRASE)}
          >
            Testar voz
          </button>
        </div>
      )}

      {label && (
        <span className={`voice-label${error ? " is-error" : ""}`}>
          {label}
        </span>
      )}

      <div className="voice-buttons">
        {isSpeechSupported() && (
          <>
            <button
              type="button"
              className={`voice-small${speakOn ? " is-on" : ""}`}
              onClick={toggleSpeak}
              aria-label={
                speakOn ? "Desligar a voz do JARVIS" : "Ligar a voz do JARVIS"
              }
              title={speakOn ? "O JARVIS fala (clica para calar)" : "O JARVIS não fala"}
            >
              <svg
                width="18"
                height="18"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M11 5 6 9H3v6h3l5 4V5z" />
                {speakOn ? (
                  <>
                    <path d="M15.5 8.5a5 5 0 0 1 0 7" />
                    <path d="M18.5 5.5a9 9 0 0 1 0 13" />
                  </>
                ) : (
                  <>
                    <path d="m16 9 5 6" />
                    <path d="m21 9-5 6" />
                  </>
                )}
              </svg>
            </button>

            <button
              type="button"
              className={`voice-small${open ? " is-on" : ""}`}
              onClick={() => setOpen((value) => !value)}
              aria-label="Escolher a voz"
              title="Escolher a voz"
            >
              <svg
                width="18"
                height="18"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M4 6h10" />
                <path d="M18 6h2" />
                <circle cx="16" cy="6" r="2" />
                <path d="M4 12h2" />
                <path d="M10 12h10" />
                <circle cx="8" cy="12" r="2" />
                <path d="M4 18h10" />
                <path d="M18 18h2" />
                <circle cx="16" cy="18" r="2" />
              </svg>
            </button>
          </>
        )}

        <button
          type="button"
          className={`voice-mic${
            recorder.state === "listening" ? " is-listening" : ""
          }${recorder.state === "transcribing" ? " is-busy" : ""}`}
          style={{ ["--level" as string]: recorder.level }}
          onClick={recorder.toggle}
          disabled={micDisabled}
          aria-label={micTitle}
          title={micTitle}
        >
          <svg
            width="22"
            height="22"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <rect x="9" y="3" width="6" height="12" rx="3" />
            <path d="M5 11a7 7 0 0 0 14 0" />
            <path d="M12 18v3" />
          </svg>
        </button>
      </div>
    </div>
  );
}

export default VoiceDock;