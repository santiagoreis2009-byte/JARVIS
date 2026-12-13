// Reconhecimento de gestos a partir dos 21 pontos de uma mão (MediaPipe).
//
// Este ficheiro não depende do browser nem de bibliotecas: recebe pontos
// e devolve gestos. Por isso pode ser testado com Node (scripts/test-gestures.mjs).
//
// Os pontos chegam como vêm da câmara (sem espelho). Aqui o eixo horizontal
// é espelhado, para que mexer a mão para a TUA direita seja "x a aumentar".

export type Point = { x: number; y: number; z?: number };

// none: sem mão | open: palma aberta | fist: punho (pausa)
// pinch: pinça (polegar + indicador) | other: qualquer outra posição
export type Pose = "none" | "open" | "fist" | "pinch" | "other";

export type SwipeDirection = "left" | "right";

export type GestureOutput = {
  // Há uma mão a ser seguida
  present: boolean;
  // Posição estável (só muda depois de algumas imagens seguidas)
  pose: Pose;
  // Para onde a palma aponta, de 0 a 1 (espelhado). Só com a palma aberta.
  aim: { x: number; y: number } | null;
  // Deslize rápido com a palma aberta
  swipe: SwipeDirection | null;
  // Quanto a mão desceu (positivo) ou subiu (negativo) com a pinça,
  // em fração da altura da imagem, desde a imagem anterior.
  scroll: number;
};

export type GestureConfig = {
  // Um dedo conta como estendido se a ponta estiver, pelo menos, tantas vezes
  // mais longe do pulso do que a articulação do meio.
  extendedRatio: number;
  // Pinça: distância polegar-indicador / tamanho da mão, para começar e acabar
  pinchEnter: number;
  pinchExit: number;
  // Imagens seguidas com a mesma posição para a aceitar
  stableFrames: number;
  // Imagens sem mão que se aguentam antes de dar a mão por perdida
  missingFrames: number;
  // Suavização do ponto de mira (0 a 1; mais baixo = mais suave)
  aimSmoothing: number;
  // Zona da imagem que corresponde ao ecrã inteiro (a mão não precisa
  // de chegar às bordas da câmara)
  aimLeft: number;
  aimRight: number;
  aimTop: number;
  aimBottom: number;
  // Deslize: distância mínima (em fração da largura), tempo máximo,
  // desvio vertical máximo e pausa entre deslizes
  swipeDistance: number;
  swipeWindowMs: number;
  swipeVerticalLimit: number;
  swipeCooldownMs: number;
  // Movimentos de pinça mais pequenos do que isto são ignorados
  scrollDeadzone: number;
};

export const DEFAULT_CONFIG: GestureConfig = {
  extendedRatio: 1.15,
  pinchEnter: 0.3,
  pinchExit: 0.5,
  stableFrames: 3,
  missingFrames: 4,
  aimSmoothing: 0.4,
  aimLeft: 0.2,
  aimRight: 0.8,
  aimTop: 0.2,
  aimBottom: 0.8,
  swipeDistance: 0.22,
  swipeWindowMs: 450,
  swipeVerticalLimit: 0.6,
  swipeCooldownMs: 1000,
  scrollDeadzone: 0.002,
};

// Índices dos pontos da mão (https://ai.google.dev/edge/mediapipe)
const WRIST = 0;
const THUMB_TIP = 4;
const INDEX_TIP = 8;
const MIDDLE_MCP = 9;

// [articulação do meio, ponta] do indicador, médio, anelar e mindinho
const FINGERS = [
  [6, 8],
  [10, 12],
  [14, 16],
  [18, 20],
] as const;

// Pontos usados para calcular o centro da palma
const PALM_POINTS = [0, 5, 9, 13, 17];

const NO_HAND: GestureOutput = {
  present: false,
  pose: "none",
  aim: null,
  swipe: null,
  scroll: 0,
};

function clamp01(value: number): number {
  return Math.max(0, Math.min(1, value));
}

function distance(a: Point, b: Point): number {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

export function createRecognizer(overrides: Partial<GestureConfig> = {}) {
  const cfg: GestureConfig = { ...DEFAULT_CONFIG, ...overrides };

  let stable: Pose = "none";
  let candidate: Pose = "none";
  let candidateFrames = 0;
  let rawPinching = false;

  let hasHand = false;
  let missing = 0;
  let last: GestureOutput = NO_HAND;

  let aim: { x: number; y: number } | null = null;
  let history: { t: number; x: number; y: number }[] = [];
  let lastSwipeAt = -Infinity;
  let pinchY: number | null = null;

  function reset() {
    stable = "none";
    candidate = "none";
    candidateFrames = 0;
    rawPinching = false;
    hasHand = false;
    missing = 0;
    last = NO_HAND;
    aim = null;
    history = [];
    pinchY = null;
  }

  // Posição da mão nesta imagem (ainda sem estabilizar)
  function classify(lm: Point[]): Pose {
    const size = distance(lm[WRIST], lm[MIDDLE_MCP]);

    if (size < 1e-6) {
      return "other";
    }

    const extended = FINGERS.map(
      ([pip, tip]) =>
        distance(lm[tip], lm[WRIST]) >
        distance(lm[pip], lm[WRIST]) * cfg.extendedRatio,
    );

    const count = extended.filter(Boolean).length;

    const ratio = distance(lm[THUMB_TIP], lm[INDEX_TIP]) / size;

    // Histerese: é mais fácil manter a pinça do que começá-la
    rawPinching = rawPinching ? ratio < cfg.pinchExit : ratio < cfg.pinchEnter;

    // Pinça: polegar e indicador juntos, com algum dos outros dedos esticado
    if (rawPinching && (extended[1] || extended[2] || extended[3])) {
      return "pinch";
    }

    // Palma aberta: indicador, médio e pelo menos mais um esticados
    if (count >= 3 && extended[0] && extended[1]) {
      return "open";
    }

    if (count <= 1) {
      return "fist";
    }

    return "other";
  }

  function update(lm: Point[] | null, t: number): GestureOutput {
    // ----- sem mão -----
    if (!lm || lm.length < 21) {
      if (!hasHand) {
        return NO_HAND;
      }

      missing += 1;

      // Falhas curtas da deteção não contam: mantém-se o estado
      if (missing < cfg.missingFrames) {
        last = { ...last, swipe: null, scroll: 0 };

        return last;
      }

      reset();

      return NO_HAND;
    }

    hasHand = true;
    missing = 0;

    // ----- posição estável (só muda depois de algumas imagens seguidas) -----
    const raw = classify(lm);

    if (raw === stable) {
      candidate = stable;
      candidateFrames = 0;
    } else {
      if (raw === candidate) {
        candidateFrames += 1;
      } else {
        candidate = raw;
        candidateFrames = 1;
      }

      if (candidateFrames >= cfg.stableFrames) {
        stable = raw;
        candidateFrames = 0;
      }
    }

    if (stable !== "open") {
      aim = null;
      history = [];
    }

    if (stable !== "pinch") {
      pinchY = null;
    }

    // Centro da palma, com o eixo horizontal espelhado
    let sumX = 0;
    let sumY = 0;

    for (const index of PALM_POINTS) {
      sumX += lm[index].x;
      sumY += lm[index].y;
    }

    const centerX = 1 - sumX / PALM_POINTS.length;
    const centerY = sumY / PALM_POINTS.length;

    // ----- palma aberta: mira e deslize -----
    let aimOut: { x: number; y: number } | null = null;
    let swipe: SwipeDirection | null = null;

    if (stable === "open") {
      const target = {
        x: clamp01((centerX - cfg.aimLeft) / (cfg.aimRight - cfg.aimLeft)),
        y: clamp01((centerY - cfg.aimTop) / (cfg.aimBottom - cfg.aimTop)),
      };

      aim = aim
        ? {
            x: aim.x + (target.x - aim.x) * cfg.aimSmoothing,
            y: aim.y + (target.y - aim.y) * cfg.aimSmoothing,
          }
        : target;

      aimOut = { x: aim.x, y: aim.y };

      history.push({ t, x: centerX, y: centerY });
      history = history.filter((point) => t - point.t <= cfg.swipeWindowMs);

      if (history.length >= 3) {
        const dx = centerX - history[0].x;
        const dy = centerY - history[0].y;

        if (
          Math.abs(dx) >= cfg.swipeDistance &&
          Math.abs(dy) <= Math.abs(dx) * cfg.swipeVerticalLimit &&
          t - lastSwipeAt >= cfg.swipeCooldownMs
        ) {
          swipe = dx > 0 ? "right" : "left";
          lastSwipeAt = t;
          history = [];
        }
      }
    }

    // ----- pinça: scroll -----
    let scroll = 0;

    if (stable === "pinch") {
      const y = (lm[THUMB_TIP].y + lm[INDEX_TIP].y) / 2;

      if (pinchY === null) {
        pinchY = y;
      } else if (Math.abs(y - pinchY) >= cfg.scrollDeadzone) {
        scroll = y - pinchY;
        pinchY = y;
      }
    }

    last = { present: true, pose: stable, aim: aimOut, swipe, scroll };

    return last;
  }

  return { update, reset };
}