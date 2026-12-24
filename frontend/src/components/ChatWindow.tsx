import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";

import Sources from "./Sources";
import ActivityList from "./ActivityList";
import Markdown from "./Markdown";
import TypingIndicator from "./TypingIndicator";
import { REPEATABLE_STEPS } from "../utils/tools";
import type { Message } from "../types";

type ChatWindowProps = {
  messages: Message[];
  isLoading: boolean;
  onRegenerate?: () => void;
  onChoice: (reply: string) => void;
};

function formatTime(time: number): string {
  return new Date(time).toLocaleTimeString("pt-PT", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function ChatWindow({
  messages,
  isLoading,
  onRegenerate,
  onChoice,
}: ChatWindowProps) {
  const scrollRef = useRef<HTMLElement>(null);
  const innerRef = useRef<HTMLDivElement>(null);

  // Está a acompanhar o fundo da conversa?
  const followingRef = useRef(true);
  const lastTopRef = useRef(0);
  const lastQuestionRef = useRef("");
  const [showJump, setShowJump] = useState(false);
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

  const setFollowing = useCallback((following: boolean) => {
    followingRef.current = following;
    setShowJump(!following);
  }, []);

  // Leva o scroll ao fundo, mas só se o utilizador não tiver subido
  const follow = useCallback(() => {
    const box = scrollRef.current;

    if (!box) return;

    const distance = box.scrollHeight - box.scrollTop - box.clientHeight;

    // Pode ter subido e o evento de scroll ainda não ter chegado
    if (distance > 2 && box.scrollTop < lastTopRef.current - 1) {
      setFollowing(false);
    } else if (distance <= 2) {
      setFollowing(true);
    }

    if (followingRef.current) {
      // Sem animação, para não "tremer" a cada pedaço de texto
      box.scrollTop = box.scrollHeight;
    }

    lastTopRef.current = box.scrollTop;
  }, [setFollowing]);

  function handleScroll() {
    const box = scrollRef.current;

    if (!box) return;

    const distance = box.scrollHeight - box.scrollTop - box.clientHeight;

    if (distance <= 2) {
      setFollowing(true);
    } else if (box.scrollTop < lastTopRef.current) {
      setFollowing(false);
    } else if (distance < 40) {
      // A descer e quase no fundo
      setFollowing(true);
    }

    lastTopRef.current = box.scrollTop;
  }

  function jumpToEnd() {
    const box = scrollRef.current;

    if (!box) return;

    setFollowing(true);
    box.scrollTo({ top: box.scrollHeight, behavior: "smooth" });
  }

  useLayoutEffect(() => {
    const question =
      messages.findLast((message) => message.sender === "user")?.id ?? "";

    // Uma pergunta nova (ou outra conversa) volta sempre ao fundo
    if (question !== lastQuestionRef.current) {
      lastQuestionRef.current = question;
      followingRef.current = true;
      lastTopRef.current = 0;
      setFollowing(true);
    }

    follow();
  }, [messages, isLoading, follow, setFollowing]);

  // A altura também muda sem mensagens novas (janela, caixa de texto)
  useEffect(() => {
    const observer = new ResizeObserver(follow);

    if (scrollRef.current) observer.observe(scrollRef.current);
    if (innerRef.current) observer.observe(innerRef.current);

    return () => observer.disconnect();
  }, [follow]);

  return (
    <div className="chat-area">
      <main className="chat-window" ref={scrollRef} onScroll={handleScroll}>
        <div className="chat-inner" ref={innerRef}>
          {messages.map((message) => {
            const steps = message.steps ?? [];
            const isWaiting = Boolean(message.pending) && !message.text;
            const hasRunningStep = steps.some(
              (step) => step.status === "running",
            );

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
                    <span
                      title="Tempo de resposta"
                      style={{ textTransform: "none" }}
                    >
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
                      <div className="typing-status" role="status">
                        <TypingIndicator />
                        <span>A preparar uma resposta…</span>
                      </div>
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

                {!message.pending && <Sources steps={steps} />}

                {/* Só o pedido mais recente pode ser respondido */}
                {message.choices?.length &&
                !isLoading &&
                message === messages[messages.length - 1] ? (
                  <div className="choices" role="group" aria-label="Respostas">
                    {message.choices.map((choice, index) => (
                      <button
                        type="button"
                        key={choice.reply}
                        onClick={() => onChoice(choice.reply)}
                      >
                        <span aria-hidden="true">{index + 1}</span>
                        {choice.label}
                      </button>
                    ))}
                    <p>ou escreve outra resposta</p>
                  </div>
                ) : null}

                {message.sender === "jarvis" && !message.pending && (
                  <div className="message-actions">
                    <button type="button" onClick={() => void copy(message)}>
                      {copied === message.id ? "Copiado" : "Copiar"}
                    </button>

                    {onRegenerate &&
                      !isLoading &&
                      steps.every((step) => REPEATABLE_STEPS.includes(step.name)) &&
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
        </div>
      </main>

      {showJump && (
        <button
          type="button"
          className="chat-jump"
          onClick={jumpToEnd}
          aria-label="Ir para a última mensagem"
          title="Ir para a última mensagem"
        >
          ↓
        </button>
      )}
    </div>
  );
}

export default ChatWindow;
