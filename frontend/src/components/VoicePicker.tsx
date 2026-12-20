import type { CSSProperties } from "react";

import {
  isNaturalVoice,
  pickVoice,
  speakSample,
} from "../voice/speech";

type VoicePickerProps = {
  voices: SpeechSynthesisVoice[];
  voiceURI: string; // "" = automática
  onVoice: (uri: string) => void;
  rate: number;
  onRate: (rate: number) => void;
};

const box: CSSProperties = {
  display: "grid",
  gap: 10,
  padding: 12,
  minWidth: 260,
  color: "#cfe9ff",
  background: "rgba(6, 16, 34, 0.94)",
  border: "1px solid rgba(34, 211, 238, 0.35)",
  borderRadius: 10,
  fontSize: 13,
};

const field: CSSProperties = {
  display: "grid",
  gap: 4,
};

const control: CSSProperties = {
  width: "100%",
  padding: "6px 8px",
  color: "inherit",
  background: "rgba(4, 12, 28, 0.9)",
  border: "1px solid rgba(34, 211, 238, 0.3)",
  borderRadius: 6,
  font: "inherit",
};

function shortName(voice: SpeechSynthesisVoice): string {
  return voice.name
    .replace(/^Microsoft\s+/i, "")
    .replace(/\s+Online\s+\(Natural\)/i, "")
    .replace(/\s+-\s+.*$/, "");
}

function label(voice: SpeechSynthesisVoice): string {
  const tag = isNaturalVoice(voice) ? " · natural" : "";

  return `${shortName(voice)}${tag} (${voice.lang})`;
}

// pt-PT primeiro, depois as mais naturais
function rank(voice: SpeechSynthesisVoice): number {
  const lang = voice.lang.toLowerCase().replace("_", "-");

  return (lang.startsWith("pt-pt") ? 0 : 2) + (isNaturalVoice(voice) ? 0 : 1);
}

function VoicePicker({
  voices,
  voiceURI,
  onVoice,
  rate,
  onRate,
}: VoicePickerProps) {
  const portuguese = voices.filter((voice) =>
    voice.lang.toLowerCase().startsWith("pt"),
  );

  const listed = [...(portuguese.length > 0 ? portuguese : voices)].sort(
    (a, b) => rank(a) - rank(b) || a.name.localeCompare(b.name),
  );

  const automatic = pickVoice(voices, "");
  const hasNatural = listed.some(isNaturalVoice);

  const choose = (uri: string) => {
    onVoice(uri);
    speakSample({ voiceURI: uri, rate });
  };

  return (
    <div style={box}>
      <label style={field}>
        Voz
        <select
          style={control}
          value={voiceURI}
          onChange={(event) => choose(event.target.value)}
        >
          <option value="">
            Automática{automatic ? ` — ${shortName(automatic)}` : ""}
          </option>

          {listed.map((voice) => (
            <option key={voice.voiceURI} value={voice.voiceURI}>
              {label(voice)}
            </option>
          ))}
        </select>
      </label>

      <label style={field}>
        Velocidade: {rate.toFixed(2)}×
        <input
          type="range"
          min={0.7}
          max={1.5}
          step={0.05}
          value={rate}
          onChange={(event) => onRate(Number(event.target.value))}
        />
      </label>

      <button
        type="button"
        style={{ ...control, cursor: "pointer", color: "#22d3ee" }}
        onClick={() => speakSample({ voiceURI, rate })}
      >
        Testar voz
      </button>

      {!hasNatural && (
        <span style={{ opacity: 0.7, fontSize: 12 }}>
          Não há vozes naturais neste navegador. No Microsoft Edge aparecem
          vozes portuguesas muito melhores (Duarte, Raquel).
        </span>
      )}
    </div>
  );
}

export default VoicePicker;