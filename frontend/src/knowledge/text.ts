// Texto da vista do conhecimento: pesquisa de notas e limpeza do Markdown
// para o painel. Funções puras.

import type { KnowledgeNode } from "../types";

// Sem acentos e em minúsculas ("Memória" encontra-se com "memoria")
export function normalize(text: string): string {
  return text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

// As notas cujo título ou etiquetas têm todas as palavras escritas.
// As que começam pelo que foi escrito vêm primeiro.
export function searchNodes(
  nodes: KnowledgeNode[],
  query: string,
): KnowledgeNode[] {
  const words = normalize(query).split(/\s+/).filter(Boolean);

  if (words.length === 0) return [];

  const joined = words.join(" ");
  const found: { node: KnowledgeNode; rank: number }[] = [];

  for (const node of nodes) {
    const title = normalize(node.title);
    const haystack = `${title} ${node.tags.map(normalize).join(" ")}`;

    if (!words.every((word) => haystack.includes(word))) continue;

    let rank = 3;

    if (title === joined) rank = 0;
    else if (title.startsWith(words[0])) rank = 1;
    else if (title.includes(words[0])) rank = 2;

    found.push({ node, rank });
  }

  found.sort(
    (a, b) => a.rank - b.rank || a.node.title.localeCompare(b.node.title),
  );

  return found.map((entry) => entry.node);
}

const WIKILINK = /\[\[([^\]|#\n]+)(?:#[^\]|\n]*)?(?:\|([^\]\n]*))?\]\]/g;

// O texto da nota como se lê no painel: sem as ligações [[ ]] em bruto,
// sem o título repetido e sem a lista "Relacionado" (o painel já mostra
// as ligações à parte).
export function readableNote(content: string, title: string): string {
  // O código fica como está
  const parts = content.split(/(```[\s\S]*?```)/g);

  let text = parts
    .map((part, index) =>
      index % 2 === 1
        ? part
        : part.replace(WIKILINK, (_match, name: string, alias?: string) =>
            (alias ?? name).trim(),
          ),
    )
    .join("");

  const lines = text.split("\n");

  const first = lines.findIndex((line) => line.trim() !== "");

  if (first >= 0 && lines[first].trim().toLowerCase() === `# ${title}`.toLowerCase()) {
    lines.splice(first, 1);
  }

  // "## Relacionado" no fim, só com itens de lista
  let heading = -1;

  lines.forEach((line, index) => {
    if (/^##\s+Relacionado\s*$/i.test(line)) heading = index;
  });

  if (
    heading >= 0 &&
    lines.slice(heading + 1).every((line) => line.trim() === "" || /^\s*[-*]\s/.test(line))
  ) {
    lines.length = heading;
  }

  text = lines.join("\n").trim();

  return text;
}
