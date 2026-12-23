import { useCallback, useEffect, useRef, useState } from "react";

import type { Message } from "../types";
import {
  MAX_SPOKEN_CHARS,
  beginSpeech,
  cancelSpeech,
  isSpeechSupported,
  pushSpeech,
  speechChunks,
  speechText,
  takeSpeakable,
  type SpeechOptions,
} from "../voice/speech";

export function useVoices(): SpeechSynthesisVoice[] {
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>(() =>
    isSpeechSupported() ? window.speechSynthesis.getVoices() : [],
  );

  useEffect(() => {
    if (!isSpeechSupported()) return;

    const synth = window.speechSynthesis;
    const update = () => setVoices(synth.getVoices());

    synth.addEventListener("voiceschanged", update);

    return () => synth.removeEventListener("voiceschanged", update);
  }, []);

  return voices;
}

// Estado de uma resposta que está a ser lida enquanto chega
type Live = {
  cursor: number; // até onde do texto bruto já foi entregue à voz
  spoken: number; // caracteres já falados (para o limite por resposta)
  begun: boolean; // já começou uma fala para esta resposta?
  head: string; // início do que foi falado (deteta texto reposto)
  read: boolean; // esta resposta é para ler? (pergunta feita por voz)
};

export function useSpeaker(
  messages: Message[],
  enabled: boolean,
  voiceURI: string,
  rate: number,
  // Diz se a pergunta que deu origem à resposta foi falada
  shouldRead: (question: string) => boolean,
) {
  const [speaking, setSpeaking] = useState(false);

  const live = useRef(new Map<string, Live>());
  const optsRef = useRef<SpeechOptions>({ voiceURI, rate });

  useEffect(() => {
    optsRef.current = { voiceURI, rate };
  }, [voiceURI, rate]);

  const stop = useCallback(() => {
    cancelSpeech();
  }, []);

  // Ler um texto completo (ex.: botão "ouvir outra vez")
  const say = useCallback((markdown: string) => {
    const chunks = speechChunks(speechText(markdown));

    if (chunks.length === 0) return;

    beginSpeech(optsRef.current, setSpeaking);
    pushSpeech(chunks);
  }, []);

  // Entrega à voz o que já se pode ler de uma resposta
  const feed = useCallback((message: Message, state: Live, final: boolean) => {
    const text = message.text;

    // O texto foi reposto ("reset") ou trocado: recomeça do zero
    if (
      state.cursor > text.length ||
      (state.head !== "" && !text.startsWith(state.head))
    ) {
      cancelSpeech();

      state.cursor = 0;
      state.spoken = 0;
      state.begun = false;
      state.head = "";
    }

    const take = takeSpeakable(text, state.cursor, final);

    if (take.cursor === state.cursor) return;

    state.cursor = take.cursor;

    if (state.head === "") {
      state.head = text.slice(0, Math.min(24, take.cursor));
    }

    const remaining = MAX_SPOKEN_CHARS - state.spoken;

    if (remaining <= 0) return;

    const spoken = speechText(take.speech, remaining);
    const chunks = speechChunks(spoken);

    if (chunks.length === 0) return;

    state.spoken += spoken.length;

    if (!state.begun) {
      state.begun = true;
      beginSpeech(optsRef.current, setSpeaking);
    }

    pushSpeech(chunks);
  }, []);

  useEffect(() => {
    for (const message of messages) {
      if (message.sender !== "jarvis") continue;

      let state = live.current.get(message.id);

      if (message.pending) {
        // Resposta nova a caminho: cala a anterior
        if (!state) {
          cancelSpeech();

          // A pergunta é a mensagem imediatamente antes da resposta
          const question = messages[messages.indexOf(message) - 1];

          state = {
            cursor: 0,
            spoken: 0,
            begun: false,
            head: "",
            read: shouldRead(question?.text ?? ""),
          };
          live.current.set(message.id, state);
        }

        if (enabled && state.read && !message.isError && !message.stopped) {
          // Vai lendo cada frase assim que fica completa
          feed(message, state, false);
        } else {
          // Pergunta escrita ou voz desligada: não se lê
          state.cursor = message.text.length;
        }

        continue;
      }

      if (state) {
        live.current.delete(message.id);

        if (message.isError || message.stopped) {
          cancelSpeech();
        } else if (enabled && state.read) {
          // Fim da resposta: lê o que faltava
          feed(message, state, true);
        }
      }
    }
  }, [messages, enabled, feed, shouldRead]);

  // Ao sair do ecrã, cala-se
  useEffect(() => cancelSpeech, []);

  return { speaking, stop, say };
}