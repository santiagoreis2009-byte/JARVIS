import { useCallback, useEffect, useRef, useState } from "react";
import type { Message } from "../types";
import {
  cancelSpeech,
  isSpeechSupported,
  speakChunks,
  speechChunks,
  speechText,
} from "../voice/speech";

// Vozes instaladas no sistema/browser (a lista chega de forma assíncrona)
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

// Fala cada resposta do JARVIS quando fica completa.
// Só fala respostas que viu a serem escritas: ao abrir uma conversa
// antiga do histórico não se põe a ler tudo.
export function useSpeaker(
  messages: Message[],
  enabled: boolean,
  voiceURI: string,
) {
  const [speaking, setSpeaking] = useState(false);

  const watching = useRef(new Set<string>());
  const voiceRef = useRef(voiceURI);

  useEffect(() => {
    voiceRef.current = voiceURI;
  }, [voiceURI]);

  const stop = useCallback(() => {
    cancelSpeech();
  }, []);

  const say = useCallback((markdown: string) => {
    const chunks = speechChunks(speechText(markdown));

    if (chunks.length === 0) return;

    setSpeaking(true);

    speakChunks(chunks, voiceRef.current, () => setSpeaking(false));
  }, []);

  useEffect(() => {
    for (const message of messages) {
      if (message.sender !== "jarvis") continue;

      if (message.pending) {
        // Resposta nova a caminho: cala a anterior
        if (!watching.current.has(message.id)) {
          watching.current.add(message.id);
          cancelSpeech();
        }

        continue;
      }

      if (watching.current.delete(message.id) && enabled && !message.isError) {
        say(message.text);
      }
    }
  }, [messages, enabled, say]);

  // Ao sair do ecrã, cala-se
  useEffect(() => cancelSpeech, []);

  return { speaking, stop, say };
}