// Evento enviado pelos gestos quando a palma aberta aponta para um sítio
// do ecrã. O orbe escuta-o (ver hooks/useOrbTilt.ts).
//
// detail: { x, y } com valores de 0 a 1 (fração do ecrã), ou null quando
// a mão deixa de apontar.

export const AIM_EVENT = "jarvis:aim";

export type AimDetail = { x: number; y: number } | null;

// Pinça mantida e a mexer sobre o mapa: quanto a mão andou desde a última
// leitura (fração do ecrã)
export const DRAG_EVENT = "jarvis:drag";

export type DragDetail = { dx: number; dy: number };

// Onde está o cursor dos gestos (em píxeis), ou null sem cursor
export const HOVER_EVENT = "jarvis:hover";

// Clique por gestos sobre o mapa (em píxeis)
export const TAP_EVENT = "jarvis:tap";

export type PointDetail = { x: number; y: number };
