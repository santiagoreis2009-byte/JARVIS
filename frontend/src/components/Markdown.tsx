import { useMemo, type ReactNode } from "react";

import "./Markdown.css";

// =========================================================
// BLOCOS (parágrafos, listas, títulos, código)
// =========================================================

type Block =
  | { type: "paragraph"; text: string }
  | { type: "heading"; level: number; text: string }
  | { type: "list"; ordered: boolean; start: number; items: string[] }
  | { type: "code"; text: string }
  | { type: "rule" };

const FENCE = /^\s*```/;
const HEADING = /^\s{0,3}(#{1,6})\s+(.*)$/;
const RULE = /^\s*([-*_])(\s*\1){2,}\s*$/;
const BULLET = /^\s*[-*•]\s+(.*)$/;
const NUMBER = /^\s*\d+[.)]\s+(.*)$/;

function isBlockStart(line: string): boolean {
  return (
    FENCE.test(line) ||
    HEADING.test(line) ||
    RULE.test(line) ||
    BULLET.test(line) ||
    NUMBER.test(line)
  );
}

function parseBlocks(source: string): Block[] {
  const lines = source.replace(/\r\n?/g, "\n").split("\n");
  const blocks: Block[] = [];

  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    if (line.trim() === "") {
      i += 1;
      continue;
    }

    // Bloco de código
    if (FENCE.test(line)) {
      const body: string[] = [];

      i += 1;

      while (i < lines.length && !FENCE.test(lines[i])) {
        body.push(lines[i]);
        i += 1;
      }

      i += 1; // fecha o bloco

      blocks.push({ type: "code", text: body.join("\n") });
      continue;
    }

    // Título
    const heading = HEADING.exec(line);

    if (heading) {
      blocks.push({
        type: "heading",
        level: heading[1].length,
        text: heading[2],
      });

      i += 1;
      continue;
    }

    // Linha separadora
    if (RULE.test(line)) {
      blocks.push({ type: "rule" });

      i += 1;
      continue;
    }

    // Lista (com marcas ou numerada)
    const isBullet = BULLET.test(line);

    if (isBullet || NUMBER.test(line)) {
      const pattern = isBullet ? BULLET : NUMBER;
      const items: string[] = [];

      // Uma lista numerada começa no número que o texto indica
      const start = isBullet ? 1 : parseInt(line.trim(), 10);

      while (i < lines.length) {
        // Linhas em branco entre itens não partem a lista
        let next = i;

        while (next < lines.length && lines[next].trim() === "") next += 1;

        const match = pattern.exec(lines[next] ?? "");

        if (!match || RULE.test(lines[next])) break;

        i = next;

        items.push(match[1]);
        i += 1;
      }

      blocks.push({ type: "list", ordered: !isBullet, start, items });
      continue;
    }

    // Parágrafo: linhas seguidas que não começam outro bloco
    const paragraph = [line];

    i += 1;

    while (
      i < lines.length &&
      lines[i].trim() !== "" &&
      !isBlockStart(lines[i])
    ) {
      paragraph.push(lines[i]);
      i += 1;
    }

    blocks.push({ type: "paragraph", text: paragraph.join("\n") });
  }

  return blocks;
}

// =========================================================
// TEXTO (negrito, itálico, código, ligações)
//
// Grupos: 1 código, 2 negrito, 3 itálico, 4 texto da ligação,
// 5 endereço da ligação (só http e https).
//
// O "_" não conta como itálico (as chaves da memória têm
// underscores) e o "*" só conta se colar ao texto, para que
// "25 * 8" fique como está.
// =========================================================

const INLINE =
  /`([^`\n]+)`|\*\*(?=\S)([^\n]*?\S)\*\*|\*(?![*\s])([^*\n]*?[^\s*])\*|\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g;

function renderInline(
  text: string,
  keyPrefix: string,
  depth = 0,
): ReactNode[] {
  const nodes: ReactNode[] = [];

  let last = 0;

  for (const match of text.matchAll(INLINE)) {
    const start = match.index ?? 0;

    if (start > last) {
      nodes.push(text.slice(last, start));
    }

    const key = `${keyPrefix}-${start}`;

    if (match[1] !== undefined) {
      nodes.push(
        <code key={key} className="md-code">
          {match[1]}
        </code>,
      );
    } else if (match[2] !== undefined) {
      nodes.push(
        <strong key={key}>
          {depth < 2 ? renderInline(match[2], key, depth + 1) : match[2]}
        </strong>,
      );
    } else if (match[3] !== undefined) {
      nodes.push(
        <em key={key}>
          {depth < 2 ? renderInline(match[3], key, depth + 1) : match[3]}
        </em>,
      );
    } else if (match[4] !== undefined && match[5] !== undefined) {
      nodes.push(
        <a key={key} href={match[5]} target="_blank" rel="noopener noreferrer">
          {depth < 2 ? renderInline(match[4], key, depth + 1) : match[4]}
        </a>,
      );
    }

    last = start + match[0].length;
  }

  if (last < text.length) {
    nodes.push(text.slice(last));
  }

  return nodes;
}

// Linhas dentro do mesmo parágrafo ficam separadas por quebras de linha
function renderLines(text: string, keyPrefix: string): ReactNode[] {
  return text.split("\n").flatMap((line, index) => {
    const nodes = renderInline(line, `${keyPrefix}-${index}`);

    return index === 0
      ? nodes
      : [<br key={`${keyPrefix}-br-${index}`} />, ...nodes];
  });
}

// =========================================================
// COMPONENTE
// =========================================================

type MarkdownProps = {
  text: string;
};

function Markdown({ text }: MarkdownProps) {
  const blocks = useMemo(() => parseBlocks(text), [text]);

  return (
    <div className="md">
      {blocks.map((block, index) => {
        const key = `b${index}`;

        switch (block.type) {
          case "heading": {
            const level = Math.min(block.level, 3);

            return (
              <p key={key} className={`md-heading md-h${level}`}>
                {renderInline(block.text, key)}
              </p>
            );
          }

          case "list": {
            const items = block.items.map((item, itemIndex) => (
              <li key={`${key}-${itemIndex}`}>
                {renderInline(item, `${key}-${itemIndex}`)}
              </li>
            ));

            return block.ordered ? (
              <ol key={key} start={block.start}>
                {items}
              </ol>
            ) : (
              <ul key={key}>{items}</ul>
            );
          }

          case "code":
            return (
              <pre key={key} className="md-pre">
                <code>{block.text}</code>
              </pre>
            );

          case "rule":
            return <hr key={key} className="md-rule" />;

          default:
            return <p key={key}>{renderLines(block.text, key)}</p>;
        }
      })}
    </div>
  );
}

export default Markdown;