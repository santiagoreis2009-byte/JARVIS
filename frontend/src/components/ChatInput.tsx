import { useEffect, useRef, useState } from "react";

import { uploadFile } from "../services/files";
import type { Draft } from "../types";

type ChatInputProps = {
  onSend: (text: string) => void;
  disabled: boolean;
  draft: Draft | null;
};

function ChatInput({ onSend, disabled, draft }: ChatInputProps) {
  const [value, setValue] = useState(draft?.text ?? "");
  const inputRef = useRef<HTMLInputElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<string[]>([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");

  async function attach(list: FileList | null) {
    if (!list?.length || uploading) return;

    setUploading(true);
    setError("");

    for (const file of Array.from(list)) {
      try {
        const name = await uploadFile(file);
        setFiles((current) => [...current, name]);
      } catch (problem) {
        setError(`${file.name}: ${(problem as Error).message}`);
      }
    }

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

  function submit() {
    if ((!value.trim() && !files.length) || disabled || uploading) return;

    const attached = files.map((name) => `[Ficheiro anexado: ${name}]`);
    const text = value.trim() || "Lê e resume o ficheiro anexado.";

    onSend([text, ...attached].join("\n"));
    setValue("");
    setFiles([]);
    setError("");
  }

  return (
    <div
      className="composer"
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        attach(e.dataTransfer.files);
      }}
    >
      <p className="composer-label">Entrada de comando</p>

      {files.map((name) => (
        <button
          key={name}
          className="composer-file"
          onClick={() => setFiles(files.filter((n) => n !== name))}
          title="Retirar da mensagem"
        >
          {name} ✕
        </button>
      ))}

      <div className="composer-box">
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
          className="send-button"
          onClick={() => fileRef.current?.click()}
          disabled={disabled || uploading}
          aria-label="Anexar ficheiro"
          title="Anexar ficheiro"
        >
          {uploading ? "…" : "📎"}
        </button>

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
          disabled={
            disabled || uploading || (!value.trim() && !files.length)
          }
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

      <p className="composer-hint">
        {error ||
          (uploading
            ? "A carregar o ficheiro..."
            : "Enter para enviar · arrasta um ficheiro para anexar")}
      </p>
    </div>
  );
}

export default ChatInput;