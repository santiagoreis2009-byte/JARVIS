import { useEffect, useRef, useState } from "react";

import { uploadFile } from "../services/files";
import type { Draft } from "../types";
import "./ChatInput.css";

// Igual a MAX_ATTACHMENTS no agent.py
const MAX_ATTACHMENTS = 5;

type ChatInputProps = {
  onSend: (text: string) => void;
  disabled: boolean;
  onStop: () => void;
  draft: Draft | null;
};

function ChatInput({ onSend, onStop, disabled, draft }: ChatInputProps) {
  const [value, setValue] = useState(draft?.text ?? "");
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<string[]>([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [dragging, setDragging] = useState(false);

  const canSend = !uploading && Boolean(value.trim() || files.length);

  async function attach(list: FileList | null) {
    if (!list?.length || uploading) return;

    setUploading(true);
    setError("");

    // Só os envios com sucesso ocupam um lugar
    let free = MAX_ATTACHMENTS - files.length;
    const failed: string[] = [];
    const ignored: string[] = [];

    for (const file of Array.from(list)) {
      if (free <= 0) {
        ignored.push(file.name);
        continue;
      }

      try {
        const name = await uploadFile(file);
        setFiles((current) => [...current, name]);
        free -= 1;
      } catch (problem) {
        failed.push(`${file.name}: ${(problem as Error).message}`);
      }
    }

    if (ignored.length) {
      failed.push(
        `Máximo de ${MAX_ATTACHMENTS} anexos. Ficaram de fora: ` +
          ignored.join(", "),
      );
    }

    setError(failed.join(" · "));

    setUploading(false);
  }

  // Foca o campo (e coloca o cursor no fim) quando fica disponível
  useEffect(() => {
    const input = inputRef.current;

    if (!disabled && input) {
      input.focus();
      input.setSelectionRange(input.value.length, input.value.length);
    }
  }, [disabled]);

  // O campo cresce com o texto (o CSS limita a altura)
  useEffect(() => {
    const input = inputRef.current;

    if (input) {
      input.style.height = "auto";
      input.style.height = `${input.scrollHeight}px`;
    }
  }, [value]);

  function submit() {
    if ((!value.trim() && !files.length) || disabled || uploading) return;

    const attached = files.map((name) => `[Ficheiro anexado: ${name}]`);
    const text = value.trim() || "Lê e resume o ficheiro anexado.";

    onSend([text, ...attached].join("\n"));
    setValue("");
    setFiles([]);
    setError("");
  }

  let hint = "Enter envia · Shift+Enter muda de linha";

  if (error) hint = error;
  else if (uploading) hint = "A carregar o ficheiro…";
  else if (dragging) hint = "Larga o ficheiro para o anexar";
  else if (disabled) hint = "Podes ir escrevendo · Esc ou ■ para parar";

  return (
    <div
      className="composer"
      onDragOver={(e) => {
        e.preventDefault();
        if (e.dataTransfer.types.includes("Files")) setDragging(true);
      }}
      onDragLeave={(e) => {
        // Passar por cima dos botões não conta como sair
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
          setDragging(false);
        }
      }}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        attach(e.dataTransfer.files);
      }}
    >
      <div
        className={`composer-box${dragging ? " dragging" : ""}`}
        onClick={(e) => {
          // Clicar em qualquer espaço vazio foca o campo
          if (!(e.target as HTMLElement).closest("button")) {
            inputRef.current?.focus();
          }
        }}
      >
        {files.length > 0 && (
          <div className="composer-files">
            {files.map((name) => (
              <button
                type="button"
                key={name}
                className="composer-file"
                onClick={() => {
                  setFiles(files.filter((n) => n !== name));
                  setError("");
                }}
                title="Retirar da mensagem"
                aria-label={`Retirar ${name}`}
              >
                <span>{name}</span>
                <span aria-hidden="true">✕</span>
              </button>
            ))}
          </div>
        )}

        <div className="composer-row">
          <input
            ref={fileRef}
            type="file"
            hidden
            multiple
            accept=".pdf,.docx,.txt,.md,.csv,.json,.log,.png,.jpg,.jpeg,.webp"
            onChange={(e) => {
              attach(e.target.files);
              e.target.value = "";
            }}
          />

          <button
            type="button"
            className="composer-button"
            onClick={() => fileRef.current?.click()}
            disabled={disabled || uploading}
            aria-label="Anexar ficheiro"
            title="Anexar ficheiro"
          >
            <svg
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M12 5v14M5 12h14" />
            </svg>
          </button>

          <textarea
            ref={inputRef}
            className="composer-input"
            rows={1}
            aria-label="Mensagem para o JARVIS"
            placeholder={
              files.length
                ? "O que queres saber sobre o ficheiro?"
                : "Pergunta ou pede alguma coisa ao JARVIS…"
            }
            value={value}
            onChange={(e) => setValue(e.target.value)}
            onPaste={(e) => {
              // Colar um ficheiro ou uma captura de ecrã anexa-o
              const pasted = e.clipboardData.files;

              if (pasted.length && !e.clipboardData.getData("text")) {
                e.preventDefault();
                if (!disabled) attach(pasted);
              }
            }}
            onKeyDown={(e) => {
              if (e.key === "Escape" && disabled) {
                e.preventDefault();
                onStop();
                return;
              }

              // Shift + Enter muda de linha
              if (
                e.key === "Enter" &&
                !e.shiftKey &&
                !e.nativeEvent.isComposing
              ) {
                e.preventDefault();
                submit();
              }
            }}
          />

          {disabled ? (
            <button
              type="button"
              className="composer-button stop"
              onClick={onStop}
              aria-label="Parar resposta"
              title="Parar resposta"
            >
              ■
            </button>
          ) : (
            <button
              type="button"
              className={`composer-button${canSend ? " ready" : ""}`}
              onClick={submit}
              disabled={!canSend}
              aria-label="Enviar mensagem"
              title="Enviar (Enter)"
            >
              <svg
                width="20"
                height="20"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.4"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M12 19V5" />
                <path d="M6 11l6-6 6 6" />
              </svg>
            </button>
          )}
        </div>
      </div>

      <p className={`composer-hint${error ? " error" : ""}`} role="status">
        {hint}
      </p>
    </div>
  );
}

export default ChatInput;
