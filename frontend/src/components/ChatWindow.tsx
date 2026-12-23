import { useEffect, useRef, useState } from "react";

import ActivityList from "./ActivityList";
import Markdown from "./Markdown";
import TypingIndicator from "./TypingIndicator";
import type { Message } from "../types";

type ChatWindowProps = {
  messages: Message[];
  isLoading: boolean;
  onRegenerate?: () => void;
};

function formatTime(time: number): string {
  return new Date(time).toLocaleTimeString("pt-PT", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function ChatWindow({ messages, isLoading, onRegenerate }: ChatWindowProps) {
  const endRef = useRef<HTMLDivElement>(null);
  const [copied, setCopied] = useState("");

  async function copy(message: Message) {
    try {
      await navigator.clipboard.writeText(message.text);
      setCopied(message.id);
      window.setTimeout(() => setCopied(""), 1500);
    } catch {
      // Sem acesso à área de transferência: o botão não muda
    }
  }

  // Durante o streaming o scroll acompanha sem animação,
  // para não "tremer" a cada pedaço de texto.
  useEffect(() => {
    endRef.current?.scrollIntoView({
      behavior: isLoading ? "auto" : "smooth",
    });
  }, [messages, isLoading]);

  return (
    <main className="chat-window">
      <div className="chat-inner">
        {messages.map((message) => {
          const steps = message.steps ?? [];
          const isWaiting = Boolean(message.pending) && !message.text;
          const hasRunningStep = steps.some((step) => step.status === "running");

          // Enquanto há uma ferramenta a correr, os cartões chegam;
          // sem balão vazio por baixo.
          const showBubble = !isWaiting || !hasRunningStep;

          // O Markdown só é formatado quando a resposta está completa
          const formatted =
            message.sender === "jarvis" &&
            !message.isError &&
            !message.pending;

          return (
            <div key={message.id} className={`message ${message.sender}`}>
              <div className="message-meta">
                <span className="message-author">
                  {message.sender === "jarvis" ? "JARVIS" : "TU"}
                </span>

                <span className="message-time">
                  {formatTime(message.time)}
                </span>

                {message.durationMs !== undefined && (
                  <span title="Tempo de resposta" style={{ textTransform: "none" }}>
                    {(message.durationMs / 1000).toLocaleString("pt-PT", {
                      maximumFractionDigits: 1,
                    })}{" "}
                    s
                  </span>
                )}

                {message.pending && (
                  <span className="message-working">a processar</span>
                )}
              </div>

              {steps.length > 0 && <ActivityList steps={steps} />}

              {showBubble && (
                <div
                  className={`bubble ${message.sender}${
                    message.isError ? " error" : ""
                  }${formatted ? " md" : ""}`}
                >
                  {isWaiting ? (
                    <TypingIndicator />
                  ) : formatted ? (
                    <Markdown text={message.text} />
                  ) : (
                    <>
                      {message.text}
                      {message.pending && (
                        <span className="caret" aria-hidden="true" />
                      )}
                    </>
                  )}
                </div>
              )}

              {message.sender === "jarvis" && !message.pending && (
                <div className="message-actions">
                  <button type="button" onClick={() => void copy(message)}>
                    {copied === message.id ? "Copiado" : "Copiar"}
                  </button>

                  {onRegenerate &&
                    !isLoading &&
                    !steps.length &&
                    message === messages[messages.length - 1] &&
                    messages[messages.length - 2]?.sender === "user" && (
                      <button type="button" onClick={onRegenerate}>
                        Repetir
                      </button>
                    )}
                </div>
              )}
            </div>
          );
        })}

        <div ref={endRef} />
      </div>
    </main>
  );
}

export default ChatWindow;