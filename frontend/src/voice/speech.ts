// Voz do JARVIS (síntese de fala do navegador).
//
// O que mudou face à versão anterior:
//  - "Sr. Reis" já não parte a frase em duas (abreviaturas, iniciais e
//    decimais não contam como fim de frase) e "Sr." é lido "Senhor".
//  - A fala funciona em fila: dá para ir juntando frases enquanto o modelo
//    ainda está a escrever (beginSpeech + pushSpeech).
//  - Os blocos são todos entregues logo ao navegador, que os liga sem o
//    intervalo que havia entre um "onend" e o "speak" seguinte.
//  - Velocidade e tom configuráveis.
//  - A voz vem do backend (Piper); se o backend falhar, usa a voz do
//    navegador como reserva.

import { getSettings } from "../settings";
import { synthesizeSpeech } from "../services/voice";

// ── Ajustes rápidos ──────────────────────────────────────────────────────
// Máximo de caracteres lidos por resposta
export const MAX_SPOKEN_CHARS = 1500;
// Tamanho máximo de cada bloco (o Chrome falha em blocos muito longos)
const MAX_CHUNK_CHARS = 200;
// Frases curtas seguidas são juntas num só bloco até este tamanho
const MERGE_CHUNK_CHARS = 160;
// Velocidade e tom por omissão (1 = normal)
export const DEFAULT_RATE = 1.05;
export const DEFAULT_PITCH = 1;

export function isSpeechSupported(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window;
}

// ── Abreviaturas ─────────────────────────────────────────────────────────

// Lidas por extenso
const TITLES: Record<string, string> = {
  sr: "Senhor",
  sra: "Senhora",
  srs: "Senhores",
  dr: "Doutor",
  dra: "Doutora",
  eng: "Engenheiro",
  engª: "Engenheira",
  prof: "Professor",
  profa: "Professora",
  exmo: "Excelentíssimo",
  exma: "Excelentíssima",
};

// Abreviaturas depois das quais o ponto NÃO é fim de frase
const NO_BREAK = new Set([
  ...Object.keys(TITLES),
  "av",
  "tel",
  "pág",
  "pag",
  "cap",
  "vs",
  "art",
  "ref",
  "aprox",
  "lda",
  "mr",
  "mrs",
  "ms",
  "st",
]);

const TITLE_RE = new RegExp(
  `(?<![\\p{L}])(${Object.keys(TITLES)
    .sort((a, b) => b.length - a.length)
    .join("|")})\\.(?=\\s*\\p{Lu})`,
  "giu",
);

// ── Texto para fala ──────────────────────────────────────────────────────

export function speechText(
  markdown: string,
  max: number = MAX_SPOKEN_CHARS,
): string {
  if (max <= 0) return "";

  const lines = markdown
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/!\[[^\]]*\]\([^)]*\)/g, " ")
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/https?:\/\/\S+/g, " ")
    .replace(/`([^`]*)`/g, "$1")
    .replace(/\p{Extended_Pictographic}/gu, "")
    .replace(TITLE_RE, (_match, key: string) => `${TITLES[key.toLowerCase()]} `)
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

  if (text.length > max) {
    const cut = text.slice(0, max);
    const end = Math.max(
      cut.lastIndexOf(". "),
      cut.lastIndexOf("! "),
      cut.lastIndexOf("? "),
    );

    text = end > 0 ? cut.slice(0, end + 1) : cut;
  }

  return text;
}

// ── Fim de frase ─────────────────────────────────────────────────────────

// Posições (exclusivas) onde uma frase acaba. Só conta um sinal seguido de
// espaço, por isso "3.5" e "www.x.pt" não partem; "Sr. Reis", "J. Silva" e
// "1. item" também não.
function sentenceEnds(text: string): number[] {
  const ends: number[] = [];
  const re = /[.!?…]+["”’')\]*_]*(?=\s)|\n/g;

  let match: RegExpExecArray | null;

  while ((match = re.exec(text)) !== null) {
    const end = match.index + match[0].length;

    if (match[0] === ".") {
      const before = text.slice(Math.max(0, match.index - 12), match.index);
      const word = /([\p{L}ª]+)$/u.exec(before)?.[1];

      if (word) {
        const initial = word.length === 1 && word === word.toUpperCase();

        if (initial || NO_BREAK.has(word.toLowerCase())) continue;
      }

      if (/(?:\n|^)[ \t]*\d{1,2}$/.test(before)) continue;
    }

    ends.push(end);
  }

  return ends;
}

function splitSentences(text: string): string[] {
  const parts: string[] = [];
  let start = 0;

  for (const end of sentenceEnds(text)) {
    const piece = text.slice(start, end).trim();

    if (piece) parts.push(piece);

    start = end;
  }

  const tail = text.slice(start).trim();

  if (tail) parts.push(tail);

  return parts;
}

// Streaming: do texto bruto (markdown) devolve a parte que já se pode
// falar, isto é, até à última frase completa. Com final = true devolve tudo
// o que falta. `cursor` é a posição até onde já foi entregue.
export function takeSpeakable(
  text: string,
  cursor: number,
  final: boolean,
): { speech: string; cursor: number } {
  let limit = text.length;

  // Bloco de código ainda aberto: não se lê
  if ((text.match(/```/g)?.length ?? 0) % 2 === 1) {
    limit = text.lastIndexOf("```");
  }

  if (limit <= cursor) return { speech: "", cursor };

  let end = cursor;

  if (final) {
    end = limit;
  } else {
    for (const position of sentenceEnds(text.slice(0, limit))) {
      if (position > cursor) end = position;
    }
  }

  return { speech: text.slice(cursor, end), cursor: end };
}

// ── Blocos ───────────────────────────────────────────────────────────────

export function speechChunks(text: string): string[] {
  const pieces: string[] = [];

  for (const sentence of splitSentences(text)) {
    let rest = sentence;

    while (rest.length > MAX_CHUNK_CHARS) {
      let cut = rest.lastIndexOf(",", MAX_CHUNK_CHARS);

      if (cut < 40) {
        cut = rest.lastIndexOf(" ", MAX_CHUNK_CHARS);
      }

      if (cut < 1) {
        cut = MAX_CHUNK_CHARS;
      }

      pieces.push(rest.slice(0, cut + 1).trim());
      rest = rest.slice(cut + 1).trim();
    }

    if (rest.length > 0) {
      pieces.push(rest);
    }
  }

  // Junta frases curtas: menos blocos = menos pausas
  const chunks: string[] = [];

  for (const piece of pieces) {
    const last = chunks[chunks.length - 1];

    if (last !== undefined && last.length + piece.length + 1 <= MERGE_CHUNK_CHARS) {
      chunks[chunks.length - 1] = `${last} ${piece}`;
    } else {
      chunks.push(piece);
    }
  }

  return chunks.filter((chunk) => /[\p{L}\p{N}]/u.test(chunk));
}

// ── Escolha da voz ───────────────────────────────────────────────────────

export function isNaturalVoice(voice: SpeechSynthesisVoice): boolean {
  return /natural|online|neural/i.test(voice.name);
}

export function pickVoice(
  voices: SpeechSynthesisVoice[],
  voiceURI: string,
): SpeechSynthesisVoice | null {
  const chosen = voices.find((voice) => voice.voiceURI === voiceURI);

  if (chosen) {
    return chosen;
  }

  // Automático: português de Portugal primeiro, depois a mais natural
  const score = (voice: SpeechSynthesisVoice): number => {
    const lang = voice.lang.toLowerCase().replace("_", "-");

    let points = 0;

    if (lang.startsWith("pt-pt")) points = 100;
    else if (lang.startsWith("pt")) points = 50;
    else return 0;

    if (isNaturalVoice(voice)) points += 30;
    if (/duarte/i.test(voice.name)) points += 5; // voz masculina
    if (/google/i.test(voice.name)) points -= 10; // cortam em textos longos

    return points;
  };

  let best: SpeechSynthesisVoice | null = null;

  for (const voice of voices) {
    if (score(voice) > 0 && (!best || score(voice) > score(best))) {
      best = voice;
    }
  }

  return best;
}

// ── Pulsos (a orbe reage a isto) ─────────────────────────────────────────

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

// ── Fila de fala ─────────────────────────────────────────────────────────

export type SpeechOptions = {
  voiceURI: string; // só conta para a voz de reserva do navegador
  rate?: number;
  volume?: number;
  pitch?: number;
};

// Cada bloco é pedido ao backend logo que chega (em paralelo) e tocado por
// ordem, por isso quase não há intervalos entre frases.
type Item = { text: string; blob: Promise<Blob | null> };

type Session = {
  opts: SpeechOptions;
  voice: SpeechSynthesisVoice | null;
  controller: AbortController;
  queue: Item[];
  playing: boolean;
  pending: number;
  speaking: boolean;
  audio: HTMLAudioElement | null;
  pulse: number | null;
  onSpeaking: (speaking: boolean) => void;
};

let session: Session | null = null;

// Backend sem voz: não se insiste durante uns segundos
let serverRetryAt = 0;
const SERVER_RETRY_MS = 20000;

// O Chrome apanha utterances antes de acabarem e perde os eventos
const alive = new Set<SpeechSynthesisUtterance>();

function refresh(s: Session) {
  const on = s.pending > 0;

  if (on !== s.speaking) {
    s.speaking = on;
    s.onSpeaking(on);
  }
}

function fetchBlob(s: Session, text: string): Promise<Blob | null> {
  if (Date.now() < serverRetryAt) return Promise.resolve(null);

  return synthesizeSpeech(text, s.opts.rate ?? DEFAULT_RATE, s.controller.signal)
    .catch(() => {
      if (!s.controller.signal.aborted) {
        serverRetryAt = Date.now() + SERVER_RETRY_MS;
      }

      return null;
    });
}

function playBlob(s: Session, blob: Blob): Promise<void> {
  return new Promise((resolve) => {
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    audio.volume = s.opts.volume ?? getSettings().volume;

    s.audio = audio;

    const done = () => {
      if (s.pulse !== null) {
        window.clearInterval(s.pulse);
        s.pulse = null;
      }

      s.audio = null;
      URL.revokeObjectURL(url);
      resolve();
    };

    audio.onplay = () => {
      emit("start");

      // A orbe reage a "word": sem fronteiras de palavra no áudio,
      // dá-se um pulso a cada instante enquanto fala
      s.pulse = window.setInterval(() => emit("word"), 170);
    };

    audio.onended = done;
    audio.onerror = done;
    audio.play().catch(done);
  });
}

// Reserva: voz do navegador
function speakBrowser(s: Session, text: string): Promise<void> {
  return new Promise((resolve) => {
    if (!isSpeechSupported()) {
      resolve();
      return;
    }

    const utterance = new SpeechSynthesisUtterance(text);

    utterance.lang = s.voice?.lang ?? "pt-PT";

    if (s.voice) {
      utterance.voice = s.voice;
    }

    utterance.rate = s.opts.rate ?? DEFAULT_RATE;
    utterance.volume = s.opts.volume ?? getSettings().volume;
    utterance.pitch = s.opts.pitch ?? DEFAULT_PITCH;

    const end = () => {
      alive.delete(utterance);
      resolve();
    };

    utterance.onstart = () => emit("start");
    utterance.onboundary = () => emit("word");
    utterance.onend = end;
    utterance.onerror = end;

    alive.add(utterance);
    window.speechSynthesis.speak(utterance);
  });
}

async function pump(s: Session) {
  if (s.playing) return;

  s.playing = true;

  while (session === s && s.queue.length > 0) {
    const item = s.queue.shift() as Item;
    const blob = await item.blob;

    if (session !== s) break;

    if (blob) {
      await playBlob(s, blob);
    } else {
      await speakBrowser(s, item.text);
    }

    if (session !== s) break;

    s.pending -= 1;
    emit("end");
    refresh(s);
  }

  s.playing = false;
}

export function cancelSpeech() {
  const s = session;

  session = null;

  if (s) {
    s.controller.abort();
    s.audio?.pause();

    if (s.pulse !== null) {
      window.clearInterval(s.pulse);
    }
  }

  if (isSpeechSupported()) {
    window.speechSynthesis.cancel();
  }

  alive.clear();

  if (s && s.speaking) {
    s.speaking = false;
    emit("end");
    s.onSpeaking(false);
  }
}

// Começa uma fala nova (cala a anterior). Depois vai-se juntando texto com
// pushSpeech. onSpeaking(true/false) diz se está mesmo a sair som.
export function beginSpeech(
  opts: SpeechOptions,
  onSpeaking: (speaking: boolean) => void,
) {
  cancelSpeech();

  session = {
    opts,
    voice: isSpeechSupported()
      ? pickVoice(window.speechSynthesis.getVoices(), opts.voiceURI)
      : null,
    controller: new AbortController(),
    queue: [],
    playing: false,
    pending: 0,
    speaking: false,
    audio: null,
    pulse: null,
    onSpeaking,
  };
}

// Junta blocos à fala em curso (não faz nada se foi cancelada)
export function pushSpeech(chunks: string[]) {
  const s = session;

  if (!s || chunks.length === 0) return;

  for (const text of chunks) {
    s.pending += 1;
    s.queue.push({ text, blob: fetchBlob(s, text) });
  }

  refresh(s);
  void pump(s);
}

// Frase de teste
export function speakSample(
  opts: SpeechOptions,
  text = "Boas, Sr. Reis! Como posso ajudar-te hoje?",
) {
  beginSpeech(opts, () => {});
  pushSpeech(speechChunks(speechText(text)));
}