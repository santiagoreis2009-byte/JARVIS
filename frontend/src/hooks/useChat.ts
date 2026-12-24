import { useCallback, useEffect, useRef, useState } from "react";

import { resetConversation, stopMessage, streamMessage } from "../services/api";
import { describeFailure } from "../utils/errors";
import { describeTool, REPEATABLE_STEPS } from "../utils/tools";
import { notesFrom } from "../utils/notes";
import type { ChatEvent, Message, Step } from "../types";

// idle: nada a acontecer
// thinking: à espera do modelo
// tool: a executar uma ferramenta
// responding: o texto está a chegar (e uns instantes depois)
export type Phase = "idle" | "thinking" | "tool" | "responding";

const RESPONDING_HOLD_MS = 700;

function newId(): string {
  return crypto.randomUUID();
}

// Passos que ficaram a meio (erro) passam a "falhou"
function settle(steps: Step[] | undefined): Step[] | undefined {
  return steps?.map((step) =>
    step.status === "running" ? { ...step, status: "error" } : step,
  );
}

export function useChat() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [phase, setPhase] = useState<Phase>("idle");

  const holdTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Permite interromper a resposta em curso
  const stopCurrent = useRef<(() => void) | null>(null);

  const stop = useCallback(() => stopCurrent.current?.(), []);

  useEffect(() => {
    return () => {
      if (holdTimer.current) {
        clearTimeout(holdTimer.current);
      }
    };
  }, []);

  // Mantém o estado "a responder" mais um instante depois do fim
  const holdResponding = useCallback(() => {
    setPhase("responding");

    if (holdTimer.current) {
      clearTimeout(holdTimer.current);
    }

    holdTimer.current = setTimeout(() => {
      setPhase("idle");
    }, RESPONDING_HOLD_MS);
  }, []);

  const send = useCallback(
    async (text: string, regenerate = false) => {
      const clean = text.trim();

      if (!clean || isLoading) return;

      if (holdTimer.current) {
        clearTimeout(holdTimer.current);
      }

      const replyId = newId();
      const started = Date.now();
      const abort = new AbortController();

      // A mensagem do JARVIS aparece logo, vazia, e vai sendo preenchida
      // Ao repetir, a resposta antiga sai e a pergunta fica
      setMessages((prev) => [
        ...(regenerate ? prev.slice(0, -1) : prev),
        ...(regenerate
          ? []
          : [
              {
                id: newId(),
                sender: "user" as const,
                text: clean,
                time: Date.now(),
              },
            ]),
        {
          id: replyId,
          sender: "jarvis",
          text: "",
          time: Date.now(),
          pending: true,
          steps: [],
        },
      ]);

      setIsLoading(true);
      setPhase("thinking");

      const state = {
        finished: false,
        stopping: false,
        received: false,
        // O texto que está no ecrã
        shown: "",
      };

      const patch = (change: (message: Message) => Message) => {
        setMessages((prev) =>
          prev.map((message) =>
            message.id === replyId ? change(message) : message,
          ),
        );
      };

      // text é a mensagem completa que aparece no balão de erro
      const fail = (text: string) => {
        state.finished = true;

        patch((message) => ({
          ...message,
          text,
          isError: true,
          pending: false,
          steps: settle(message.steps),
        }));

        setPhase("idle");
      };

      const handle = (event: ChatEvent) => {
        state.received = true;

        // Depois de "parar", o texto no ecrã já não muda
        if (state.stopping && (event.type === "token" || event.type === "reset")) {
          return;
        }

        if (event.type === "token") state.shown += event.text;
        if (event.type === "reset") state.shown = "";

        switch (event.type) {
          case "status":
            setPhase("thinking");
            break;

          case "token":
            setPhase("responding");

            patch((message) => ({
              ...message,
              text: message.text + event.text,
            }));
            break;

          case "reset":
            patch((message) => ({ ...message, text: "" }));
            break;

          case "tool_start": {
            const info = describeTool(event.name, event.arguments);

            setPhase("tool");

            patch((message) => ({
              ...message,
              steps: [
                ...(message.steps ?? []),
                {
                  id: newId(),
                  name: event.name,
                  runningLabel: info.runningLabel,
                  doneLabel: info.doneLabel,
                  detail: info.detail,
                  status: "running",
                  startedAt: Date.now(),
                  args: event.arguments,
                },
              ],
            }));
            break;
          }

          case "tool_end":
            setPhase("thinking");

            patch((message) => {
              const steps = [...(message.steps ?? [])];

              // Fecha o último passo em curso com este nome
              for (let i = steps.length - 1; i >= 0; i--) {
                if (
                  steps[i].name === event.name &&
                  steps[i].status === "running"
                ) {
                  steps[i] = {
                    ...steps[i],
                    status: event.ok ? "done" : "error",
                    result: event.result,
                    notes: notesFrom(
                      event.name,
                      steps[i].args ?? {},
                      event.result,
                    ),
                    durationMs: Date.now() - (steps[i].startedAt ?? Date.now()),
                  };
                  break;
                }
              }

              return { ...message, steps };
            });
            break;

          case "done":
            state.finished = true;

            patch((message) => ({
              ...message,
              text: event.response,
              choices: event.options,
              pending: false,
              durationMs: Date.now() - started,
            }));

            holdResponding();
            break;

          case "error":
            fail(event.message);
            break;
        }
      };

      // O mesmo formato que o backend guarda
      const markStopped = () => {
        patch((message) => ({
          ...message,
          text: message.text
            ? `${message.text}\n\n(Resposta interrompida)`
            : "(Resposta interrompida)",
          pending: false,
          stopped: true,
          steps: settle(message.steps),
          durationMs: Date.now() - started,
        }));
        setPhase("idle");
      };

      // Primeiro o backend guarda o texto parcial, só depois se desliga
      stopCurrent.current = async () => {
        if (state.stopping || state.finished) return;
        state.stopping = true;

        let applied: boolean | null = null;

        try {
          applied = await stopMessage(replyId, state.shown);
        } catch {
          // Sem backend: desliga na mesma
        }

        // O backend já tinha terminado: deixa chegar a resposta completa
        if (applied === false && state.received) return;

        abort.abort();
      };

      try {
        await streamMessage(clean, handle, abort.signal, regenerate, replyId);

        if (!state.finished) {
          if (state.stopping) markStopped();
          else fail("A ligação com o backend foi interrompida.");
        }
      } catch (error) {
        if (state.stopping) {
          markStopped();
        } else {
          fail(describeFailure(error));
        }
      } finally {
        setIsLoading(false);
      }
    },
    [isLoading, holdResponding],
  );

  // Mostra mensagens já existentes (conversa aberta do histórico).
  // Com uma lista vazia, volta ao ecrã inicial.
  const load = useCallback((loaded: Message[]) => {
    if (holdTimer.current) {
      clearTimeout(holdTimer.current);
    }

    setMessages(loaded);
    setPhase("idle");
  }, []);

  // Mostra uma conversa recuperada ao abrir a página, mas só se o
  // ecrã ainda estiver vazio (nunca apaga mensagens já enviadas).
  const restore = useCallback((loaded: Message[]) => {
    setMessages((prev) => (prev.length === 0 ? loaded : prev));
  }, []);

  // Começa uma conversa nova. Só limpa o ecrã se o backend também
  // limpou o histórico, para os dois não ficarem desencontrados.
  const reset = useCallback(async () => {
    if (isLoading) return;

    if (holdTimer.current) {
      clearTimeout(holdTimer.current);
    }

    try {
      await resetConversation();

      setMessages([]);
      setPhase("idle");
    } catch (error) {
      setMessages((prev) => [
        ...prev,
        {
          id: newId(),
          sender: "jarvis",
          text: `Não consegui iniciar uma nova conversa. ${describeFailure(error)}`,
          time: Date.now(),
          isError: true,
        },
      ]);
    }
  }, [isLoading]);

  // Outra resposta à última pergunta. Só sem ações, para não as repetir.
  const regenerate = useCallback(() => {
    const reply = messages[messages.length - 1];
    const question = messages[messages.length - 2];

    if (reply?.sender !== "jarvis" || question?.sender !== "user") return;
    if (reply.pending) return;
    if (reply.steps?.some((step) => !REPEATABLE_STEPS.includes(step.name))) return;

    void send(question.text, true);
  }, [messages, send]);

  return {
    messages,
    isLoading,
    phase,
    send,
    stop,
    regenerate,
    reset,
    load,
    restore,
  };
}