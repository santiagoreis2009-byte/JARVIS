// Categorias do cofre (as mesmas do backend, em vault.py): nome e cor.
// A cor é a da estrela no grafo e a da etiqueta no painel.

export const CATEGORY_ORDER = [
  "conhecimento",
  "projetos",
  "tecnologia",
  "conceitos",
];

const LABELS: Record<string, string> = {
  conhecimento: "Conhecimento",
  projetos: "Projetos",
  tecnologia: "Tecnologia",
  conceitos: "Conceitos",
};

const COLORS: Record<string, string> = {
  conhecimento: "#00e5ff",
  projetos: "#ff8a3d",
  tecnologia: "#4d9dff",
  conceitos: "#b79cff",
};

const FALLBACK_COLOR = "#7f93aa";

export function categoryLabel(category: string): string {
  return LABELS[category] ?? category;
}

export function categoryColor(category: string): string {
  return COLORS[category] ?? FALLBACK_COLOR;
}

// "#rrggbb" -> [r, g, b] com valores de 0 a 1
export function hexToRgb(hex: string): [number, number, number] {
  const value = Number.parseInt(hex.slice(1), 16);

  return [
    ((value >> 16) & 255) / 255,
    ((value >> 8) & 255) / 255,
    (value & 255) / 255,
  ];
}
