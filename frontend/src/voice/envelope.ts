// Matemática do "pulsar" da orbe enquanto o JARVIS fala.
// O browser não deixa medir o volume da voz do sistema, por isso o
// volume é simulado: um ritmo parecido com sílabas, mais um pico a
// cada palavra (quando a voz avisa) e silêncio nas pausas.

// Nível alvo (0 a 1) no instante t (segundos)
export function speechTarget(
  t: number,
  talking: boolean,
  spike: number,
): number {
  if (!talking) return 0;

  const wobble = 0.5 + 0.5 * Math.sin(t * 19) * Math.sin(t * 7.3 + 1.3);

  return Math.min(1, 0.3 + 0.4 * wobble + 0.3 * spike);
}

// Sobe depressa e desce devagar, como o volume de uma voz
export function smooth(level: number, target: number): number {
  const factor = target > level ? 0.35 : 0.12;

  return level + (target - level) * factor;
}