export type ToolDescription = {
  runningLabel: string;
  doneLabel: string;
  detail?: string;
};

function text(value: unknown): string | undefined {
  return typeof value === "string" && value.trim() ? value.trim() : undefined;
}

// As regras permanentes ("a partir de agora...") guardam-se na categoria
// "instruções"; no ecrã aparecem como "instrução" e não como "memória".
function isInstruction(args: Record<string, unknown>): boolean {
  const category = text(args.category);

  return category !== undefined && /^instru|^regra/i.test(category);
}

function describeMemory(args: Record<string, unknown>): ToolDescription {
  const detail = text(args.key) ?? text(args.query);

  switch (text(args.action)) {
    case "save":
      if (isInstruction(args)) {
        return {
          runningLabel: "A guardar a instrução",
          doneLabel: "Instrução guardada",
          detail,
        };
      }

      return {
        runningLabel: "A guardar na memória",
        doneLabel: "Memória guardada",
        detail,
      };

    case "get":
      return {
        runningLabel: "A consultar a memória",
        doneLabel: "Memória consultada",
        detail,
      };

    case "search":
      return {
        runningLabel: "A pesquisar na memória",
        doneLabel: "Memória pesquisada",
        detail,
      };

    case "list":
      return {
        runningLabel: "A listar a memória",
        doneLabel: "Memória listada",
      };

    case "delete":
      return {
        runningLabel: "A apagar da memória",
        doneLabel: "Memória apagada",
        detail,
      };

    default:
      return {
        runningLabel: "A usar a memória",
        doneLabel: "Memória",
        detail,
      };
  }
}

// Passos que só consultam: não impedem o botão "Repetir".
// Igual a READ_ONLY_TOOLS em backend/app/brain/brain.py
// ("context" e "attachment" são passos automáticos, só do ecrã)
export const REPEATABLE_STEPS = [
  "context",
  "attachment",
  "calculator",
  "time",
  "system_info",
  "weather",
  "web_search",
  "library_docs",
  "document",
  "screen_analyze",
];

// Texto amigável (em português) para cada ferramenta
export function describeTool(
  name: string,
  args: Record<string, unknown>,
): ToolDescription {
  switch (name) {
    case "context":
      return {
        runningLabel: "A consultar as notas",
        doneLabel: "Notas consultadas",
      };

    case "attachment":
      return {
        runningLabel: "A analisar o documento",
        doneLabel: "Documento analisado",
        detail: text(args.name),
      };

    case "screen_analyze":
      return {
        runningLabel: "A analisar o ecrã",
        doneLabel: "Ecrã analisado",
      };

    case "calculator":
      return {
        runningLabel: "A calcular",
        doneLabel: "Cálculo feito",
        detail: text(args.expression),
      };

    case "time":
      return {
        runningLabel: "A consultar as horas",
        doneLabel: "Horas consultadas",
      };

    case "system_info":
      return {
        runningLabel: "A ler o estado do computador",
        doneLabel: "Estado do computador lido",
      };

    case "weather":
      return {
        runningLabel: "A consultar o tempo",
        doneLabel: "Tempo consultado",
        detail: text(args.location),
      };

    case "web_search":
      return {
        runningLabel: "A pesquisar na Internet",
        doneLabel: "Pesquisa na Internet",
        detail: text(args.query),
      };

    case "read_page":
      return {
        runningLabel: text(args.note_title)
          ? "A ler a página e a escrever a nota"
          : "A ler a página",
        doneLabel: text(args.note_title) ? "Nota criada da página" : "Página lida",
        detail: text(args.url),
      };

    case "knowledge":
      return {
        runningLabel: "A usar as notas",
        doneLabel: "Notas",
        detail: text(args.title) ?? text(args.query),
      };

    case "github":
      return {
        runningLabel: "A consultar o GitHub",
        doneLabel: "GitHub",
        detail: [text(args.action), text(args.repo), text(args.path)]
          .filter(Boolean)
          .join(" · "),
      };

    case "library_docs":
      return {
        runningLabel: "A consultar a documentação",
        doneLabel: "Documentação consultada",
        detail: text(args.library),
      };

    case "run_code":
      return {
        runningLabel:
          text(args.action) === "test" ? "A testar o código" : "A executar o código",
        doneLabel:
          text(args.action) === "test" ? "Testes executados" : "Código executado",
        detail: text(args.project) ?? text(args.language),
      };

    case "reminder":
      return {
        runningLabel: "A tratar do lembrete",
        doneLabel: "Lembretes",
        detail: text(args.text),
      };

    case "document":
      return {
        runningLabel: "A ler os documentos",
        doneLabel: "Documentos",
        detail: text(args.name) ?? text(args.query),
      };

    case "spotify":
      return {
        runningLabel: "No Spotify",
        doneLabel: "Spotify",
        detail: text(args.query),
      };

    case "open_app":
      return {
        runningLabel: "A abrir",
        doneLabel: "Aberto",
        detail: text(args.name),
      };

    case "project":
      return {
        runningLabel: "A ler o projeto",
        doneLabel: "Projeto consultado",
        detail: text(args.path) ?? text(args.query),
      };

    case "memory":
      return describeMemory(args);

    default:
      return {
        runningLabel: `A usar ${name}`,
        doneLabel: name,
      };
  }
}