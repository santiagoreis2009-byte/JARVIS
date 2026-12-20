// O que a voz está a fazer neste momento (a orbe e o resto do ecrã reagem)
export type VoiceActivity =
  | "idle"
  | "listening"
  | "transcribing"
  | "speaking";