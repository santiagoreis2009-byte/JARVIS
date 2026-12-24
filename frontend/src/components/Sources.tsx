import { useState } from "react";

import "./Sources.css";
import Markdown from "./Markdown";
import { fetchKnowledgeNote } from "../services/knowledge";
import type { Step } from "../types";

// As notas que o modelo recebeu para esta resposta; um clique abre-as
function Sources({ steps }: { steps: Step[] }) {
  const titles = [...new Set(steps.flatMap((step) => step.notes ?? []))];
  const [open, setOpen] = useState("");
  const [content, setContent] = useState("");

  if (titles.length === 0) return null;

  async function toggle(title: string) {
    if (open === title) {
      setOpen("");
      return;
    }

    setOpen(title);
    setContent("A abrir a nota…");

    try {
      setContent((await fetchKnowledgeNote(title)).content);
    } catch (error) {
      setContent(
        error instanceof Error ? error.message : "Não consegui abrir a nota.",
      );
    }
  }

  return (
    <div className="sources">
      <span className="sources-title">Notas consultadas</span>

      {titles.map((title) => (
        <button
          key={title}
          type="button"
          aria-expanded={open === title}
          onClick={() => toggle(title)}
        >
          {title}
        </button>
      ))}

      {open && (
        <div className="sources-note bubble md">
          <Markdown text={content} />
        </div>
      )}
    </div>
  );
}

export default Sources;
