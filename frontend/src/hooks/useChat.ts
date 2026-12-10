import { useCallback, useEffect, useRef, useState } from "react";

import { resetConversation, streamMessage } from "../services/api";
import { describeFailure } from "../utils/errors";
import { describeTool } from "../utils/tools";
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
    async (text: string) => {
      const clean = text.trim();

      if (!clean || isLoading) return;

      if (holdTimer.current) {
        clearTimeout(holdTimer.current);
      }

      const replyId = newId();

      // A mensagem do JARVIS aparece logo, vazia, e vai sendo preenchida
      setMessages((prev) => [
        ...prev,
        { id: newId(), sender: "user", text: clean, time: Date.now() },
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

      const state = { finished: false };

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
              pending: false,
            }));

            holdResponding();
            break;

          case "error":
            fail(event.message);
            break;
        }
      };

      try {
        await streamMessage(clean, handle);

        if (!state.finished) {
          fail("A ligação com o backend foi interrompida.");
        }
      } catch (error) {
        fail(describeFailure(error));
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

  return { messages, isLoading, phase, send, reset, load, restore };
}