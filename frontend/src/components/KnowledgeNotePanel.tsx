import { useMemo } from "react";

import "./KnowledgeNotePanel.css";
import Markdown from "./Markdown";
import { useKnowledgeNote } from "../hooks/useKnowledgeGraph";
import { categoryColor, categoryLabel } from "../knowledge/categories";
import { readableNote } from "../knowledge/text";

type KnowledgeNotePanelProps = {
  title: string;
  // Categoria de cada nota (para pintar as ligações)
  categories: ReadonlyMap<string, string>;
  onClose: () => void;
  // Saltar para outra nota
  onOpen: (title: string) => void;
};

type LinkListProps = {
  heading: string;
  titles: string[];
  categories: ReadonlyMap<string, string>;
  onOpen: (title: string) => void;
};

function LinkList({ heading, titles, categories, onOpen }: LinkListProps) {
  if (titles.length === 0) return null;

  return (
    <section className="kn-links">
      <h4 className="kn-links-title">
        <span>{heading}</span>
        <span className="kn-count">{titles.length}</span>
      </h4>

      <ul className="kn-link-list">
        {titles.map((title) => (
          <li key={title}>
            <button
              type="button"
              className="kn-link"
              onClick={() => onOpen(title)}
            >
              <span
                className="kn-dot"
                style={{ background: categoryColor(categories.get(title) ?? "") }}
                aria-hidden="true"
              />
              {title}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function KnowledgeNotePanel({
  title,
  categories,
  onClose,
  onOpen,
}: KnowledgeNotePanelProps) {
  const { note, error, loading } = useKnowledgeNote(title);

  const text = useMemo(
    () => (note ? readableNote(note.content, note.title) : ""),
    [note],
  );

  const category = note?.category ?? categories.get(title) ?? "";
  const color = categoryColor(category);

  return (
    <aside className="kn-panel" aria-label={`Nota ${title}`}>
      <header className="kn-head">
        <div className="kn-head-text">
          {category && (
            <span
              className="kn-chip"
              style={{ ["--chip" as string]: color }}
            >
              {categoryLabel(category)}
            </span>
          )}

          <h3 className="kn-title">{title}</h3>

          {note && (
            <p className="kn-meta">
              {note.updated && <span>Atualizada {note.updated}</span>}
            </p>
          )}
        </div>

        <button
          type="button"
          className="kn-close"
          aria-label="Fechar a nota"
          onClick={onClose}
        >
          <svg
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            aria-hidden="true"
          >
            <path d="M6 6l12 12M18 6L6 18" />
          </svg>
        </button>
      </header>

      <div className="kn-body" key={title}>
        {loading && (
          <div className="kn-skeleton" aria-hidden="true">
            <span />
            <span />
            <span />
          </div>
        )}

        {error && (
          <p className="kn-error" role="alert">
            {error}
          </p>
        )}

        {note && (
          <>
            {note.tags.length > 0 && (
              <ul className="kn-tags">
                {note.tags.map((tag) => (
                  <li key={tag}>#{tag}</li>
                ))}
              </ul>
            )}

            {text ? (
              <Markdown text={text} />
            ) : (
              <p className="kn-empty">Esta nota ainda não tem texto.</p>
            )}

            {note.truncated && (
              <p className="kn-empty">A nota é muito grande e foi cortada.</p>
            )}

            <LinkList
              heading="Liga para"
              titles={note.links}
              categories={categories}
              onOpen={onOpen}
            />

            <LinkList
              heading="Referida por"
              titles={note.backlinks}
              categories={categories}
              onOpen={onOpen}
            />
          </>
        )}
      </div>
    </aside>
  );
}

export default KnowledgeNotePanel;
