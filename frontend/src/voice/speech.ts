// Voz do JARVIS (texto -> fala), com as vozes do próprio sistema/browser.

// Respostas longas (documentação, código) não se lêem até ao fim
const MAX_SPOKEN_CHARS = 700;

// O Chrome corta frases muito longas: fala-se por pedaços
const MAX_CHUNK_CHARS = 200;

export function isSpeechSupported(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window;
}

// Limpa o Markdown e o que não se deve ler em voz alta
export function speechText(markdown: string): string {
  const lines = markdown
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/!\[[^\]]*\]\([^)]*\)/g, " ")
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/https?:\/\/\S+/g, " ")
    .replace(/`([^`]*)`/g, "$1")
    .replace(/\p{Extended_Pictographic}/gu, "")
    .split("\n")
    .map((line) =>
      line
        .replace(/^\s*(?:#{1,6}|>|[-*+]|\d+[.)])\s+/, "")
        .replace(/[*_~|]/g, "")
        .trim(),
    )
    .filter((line) => line.length > 0)
    .map((line) => (/[.!?…:;]$/.test(line) ? line : `${line}.`));

  let text = lines.join(" ").replace(/\s+/g, " ").trim();

  if (text.length > MAX_SPOKEN_CHARS) {
    const cut = text.slice(0, MAX_SPOKEN_CHARS);
    const end = Math.max(
      cut.lastIndexOf(". "),
      cut.lastIndexOf("! "),
      cut.lastIndexOf("? "),
    );

    text = end > 0 ? cut.slice(0, end + 1) : cut;
  }

  return text;
}

// Divide em frases curtas, para falar por partes
export function speechChunks(text: string): string[] {
  const sentences = text.match(/[^.!?…]+[.!?…]*/g) ?? [];
  const chunks: string[] = [];

  for (const sentence of sentences) {
    let rest = sentence.trim();

    while (rest.length > MAX_CHUNK_CHARS) {
      let cut = rest.lastIndexOf(",", MAX_CHUNK_CHARS);

      if (cut < 40) {
        cut = rest.lastIndexOf(" ", MAX_CHUNK_CHARS);
      }

      if (cut < 1) {
        cut = MAX_CHUNK_CHARS;
      }

      chunks.push(rest.slice(0, cut + 1).trim());
      rest = rest.slice(cut + 1).trim();
    }

    if (rest.length > 0) {
      chunks.push(rest);
    }
  }

  return chunks.filter((chunk) => /[\p{L}\p{N}]/u.test(chunk));
}

// A voz escolhida, ou a melhor em português (de Portugal) que existir
export function pickVoice(
  voices: SpeechSynthesisVoice[],
  voiceURI: string,
): SpeechSynthesisVoice | null {
  const chosen = voices.find((voice) => voice.voiceURI === voiceURI);

  if (chosen) {
    return chosen;
  }

  const score = (voice: SpeechSynthesisVoice): number => {
    const lang = voice.lang.toLowerCase().replace("_", "-");
    const natural = /natural|online/i.test(voice.name);

    if (lang.startsWith("pt-pt")) return natural ? 5 : 4;
    if (lang.startsWith("pt")) return natural ? 3 : 2;

    return 0;
  };

  let best: SpeechSynthesisVoice | null = null;

  for (const voice of voices) {
    if (score(voice) > 0 && (!best || score(voice) > score(best))) {
      best = voice;
    }
  }

  return best;
}

// Avisos do que a voz está a fazer (a orbe pulsa com eles)
export type SpeechPulse = "start" | "word" | "end";

const pulseListeners = new Set<(pulse: SpeechPulse) => void>();

export function onSpeechPulse(
  listener: (pulse: SpeechPulse) => void,
): () => void {
  pulseListeners.add(listener);

  return () => {
    pulseListeners.delete(listener);
  };
}

function emit(pulse: SpeechPulse) {
  pulseListeners.forEach((listener) => listener(pulse));
}

// Só uma fala de cada vez: um número novo cancela a anterior
let runId = 0;
let activeDone: (() => void) | null = null;

export function cancelSpeech() {
  runId += 1;

  if (isSpeechSupported()) {
    window.speechSynthesis.cancel();
  }

  const done = activeDone;

  activeDone = null;

  done?.();
}

export function speakChunks(
  chunks: string[],
  voiceURI: string,
  onDone: () => void,
) {
  if (!isSpeechSupported() || chunks.length === 0) {
    onDone();
    return;
  }

  cancelSpeech();

  const run = runId;
  const synth = window.speechSynthesis;
  const voice = pickVoice(synth.getVoices(), voiceURI);

  activeDone = onDone;

  let index = 0;

  const next = () => {
    if (run !== runId) return;

    if (index >= chunks.length) {
      activeDone = null;
      onDone();
      return;
    }

    const utterance = new SpeechSynthesisUtterance(chunks[index]);

    index += 1;

    utterance.lang = voice?.lang ?? "pt-PT";

    if (voice) {
      utterance.voice = voice;
    }

    utterance.onstart = () => emit("start");
    utterance.onboundary = () => emit("word");

    utterance.onend = () => {
      emit("end");
      next();
    };

    utterance.onerror = () => {
      emit("end");
      next();
    };

    synth.speak(utterance);
  };

  // O Chrome ignora um speak() logo a seguir a um cancel()
  window.setTimeout(next, 60);
}