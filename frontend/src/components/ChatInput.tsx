import { useEffect, useRef, useState } from "react";

import type { Draft } from "../types";

type ChatInputProps = {
  onSend: (text: string) => void;
  disabled: boolean;
  draft: Draft | null;
};

function ChatInput({ onSend, disabled, draft }: ChatInputProps) {
  const [value, setValue] = useState(draft?.text ?? "");
  const inputRef = useRef<HTMLInputElement>(null);

  // Foca o campo (e coloca o cursor no fim) quando fica disponível
  useEffect(() => {
    const input = inputRef.current;

    if (!disabled && input) {
      input.focus();
      input.setSelectionRange(input.value.length, input.value.length);
    }
  }, [disabled]);

  function submit() {
    if (!value.trim() || disabled) return;

    onSend(value);
    setValue("");
  }

  return (
    <div className="composer">
      <p className="composer-label">Entrada de comando</p>

      <div className="composer-box">
        <input
          ref={inputRef}
          className="composer-input"
          type="text"
          placeholder="Escreve um comando ou pergunta..."
          value={value}
          disabled={disabled}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              submit();
            }
          }}
        />

        <button
          className="send-button"
          onClick={submit}
          disabled={disabled || !value.trim()}
          aria-label="Enviar mensagem"
        >
          <svg
            width="18"
            height="18"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M5 12h14" />
            <path d="M13 6l6 6-6 6" />
          </svg>
        </button>
      </div>

      <p className="composer-hint">Enter para enviar</p>
    </div>
  );
}

export default ChatInput;