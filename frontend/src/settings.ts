// Preferências do utilizador, guardadas neste browser
import { useSyncExternalStore } from "react";

export const SHORTCUT_LABELS = {
  focus: "Escrever uma mensagem",
  newChat: "Nova conversa",
  mic: "Ligar ou desligar o microfone",
  widgets: "Mostrar ou esconder widgets",
  mini: "Modo orbe",
  holo: "Modo holo",
  settings: "Abrir definições",
};

export type ShortcutId = keyof typeof SHORTCUT_LABELS;

export type Settings = {
  speak: boolean;
  rate: number;
  volume: number;
  widgets: boolean;
  animations: "full" | "reduced" | "off";
  notifications: boolean;
  mini: boolean;
  shortcuts: Record<ShortcutId, string>;
};

const KEY = "jarvis.settings";

export const DEFAULT_SHORTCUTS: Record<ShortcutId, string> = {
  focus: "Ctrl+L",
  newChat: "Alt+N",
  mic: "Alt+V",
  widgets: "Alt+W",
  mini: "Alt+M",
  holo: "Alt+H",
  settings: "Alt+S",
};

function read(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function load(): Settings {
  let saved: Partial<Settings> = {};

  try {
    saved = JSON.parse(read(KEY) ?? "{}") ?? {};
  } catch {
    // Ficheiro estragado: usa os valores por defeito
  }

  return {
    // As chaves "jarvis.voice.*" são as usadas antes das definições
    speak: read("jarvis.voice.speak") !== "off",
    rate: Number(read("jarvis.voice.rate")) || 1,
    volume: 1,
    widgets: true,
    animations: "full",
    notifications: true,
    mini: false,
    ...saved,
    shortcuts: { ...DEFAULT_SHORTCUTS, ...saved.shortcuts },
  };
}

let current = load();
const listeners = new Set<() => void>();

export function getSettings(): Settings {
  return current;
}

export function updateSettings(changes: Partial<Settings>) {
  current = { ...current, ...changes };

  try {
    window.localStorage.setItem(KEY, JSON.stringify(current));
  } catch {
    // Sem armazenamento: só vale até recarregar
  }

  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);

  return () => {
    listeners.delete(listener);
  };
}

export function useSettings(): Settings {
  return useSyncExternalStore(subscribe, getSettings);
}

// "Ctrl+Shift+K", ou "" se não servir de atalho (tem de ter Ctrl ou Alt,
// para não disparar enquanto se escreve)
export function comboFrom(event: KeyboardEvent): string {
  // AltGr (para escrever @ ou €) não é um atalho
  if (event.getModifierState("AltGraph")) return "";
  if (!event.ctrlKey && !event.altKey) return "";

  const key = event.key;

  if (["Control", "Alt", "Shift", "Meta", "Dead"].includes(key)) return "";

  return [
    event.ctrlKey && "Ctrl",
    event.altKey && "Alt",
    event.shiftKey && "Shift",
    key.length === 1 ? key.toUpperCase() : key,
  ]
    .filter(Boolean)
    .join("+");
}
