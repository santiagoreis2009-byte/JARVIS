// Evento enviado pelos gestos quando a palma aberta aponta para um sítio
// do ecrã. O orbe escuta-o (ver hooks/useOrbTilt.ts).
//
// detail: { x, y } com valores de 0 a 1 (fração do ecrã), ou null quando
// a mão deixa de apontar.

export const AIM_EVENT = "jarvis:aim";

export type AimDetail = { x: number; y: number } | null;