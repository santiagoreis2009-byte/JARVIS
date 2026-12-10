export type ToolDescription = {
  runningLabel: string;
  doneLabel: string;
  detail?: string;
};

function text(value: unknown): string | undefined {
  return typeof value === "string" && value.trim() ? value.trim() : undefined;
}

function describeMemory(args: Record<string, unknown>): ToolDescription {
  const detail = text(args.key) ?? text(args.query);

  switch (text(args.action)) {
    case "save":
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

// Texto amigável (em português) para cada ferramenta
export function describeTool(
  name: string,
  args: Record<string, unknown>,
): ToolDescription {
  switch (name) {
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

    case "memory":
      return describeMemory(args);

    default:
      return {
        runningLabel: `A usar ${name}`,
        doneLabel: name,
      };
  }
}