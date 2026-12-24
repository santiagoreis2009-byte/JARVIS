import type { OrbState } from "../types";

export function greeting(now: Date, name: string): string {
  const hour = now.getHours();
  const hello =
    hour >= 6 && hour < 12
      ? "Bom dia"
      : hour >= 12 && hour < 20
        ? "Boa tarde"
        : "Boa noite";

  return name ? `${hello}, ${name}` : hello;
}

// Frases só para ler no ecrã: a voz não as diz
export function stateLine(state: OrbState, activity = ""): string {
  const lines: Record<OrbState, string> = {
    idle: "À sua disposição. Como posso ajudar?",
    listening: "Estou a ouvir.",
    thinking: "A analisar o pedido.",
    responding: "A responder.",
    speaking: "A responder em voz alta.",
    working: "A executar uma tarefa.",
    offline: "",
  };

  return (state === "thinking" || state === "working") && activity ? `${activity}…` : lines[state];
}
