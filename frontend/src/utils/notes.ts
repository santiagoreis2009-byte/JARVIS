// Títulos das notas que um passo entregou ao modelo
export function notesFrom(
  name: string,
  args: Record<string, unknown>,
  result: string,
): string[] {
  if (name === "context") {
    return Array.isArray(args.notes) ? args.notes.map(String) : [];
  }

  if (name !== "knowledge") return [];

  if (args.action === "read") {
    // Só conta se a nota foi mesmo lida
    const found = /^Nota (?:.*\/)?(.+?)\.md:/.exec(result);

    return found ? [found[1]] : [];
  }

  if (args.action === "search") {
    return [...result.matchAll(/^\[(?:.*\/)?(.+?)\.md\]/gm)].map(
      (match) => match[1],
    );
  }

  return [];
}
