// Gestos com as duas mãos (MediaPipe).
//
//   Mão do cursor (a direita, por defeito)
//     palma aberta ou dedo a apontar   move o cursor
//     pinça dupla                      clique
//     pinça mantida e a mexer          scroll
//     punho                            pausa (o cursor esconde-se)
//   Outra mão (a esquerda, por defeito)
//     deslize rápido                   muda de vista
//   As duas mãos
//     palmas abertas a afastar         nova conversa
//     as duas em pinça a afastar/juntar  zoom
//     os dois punhos mantidos          repor o zoom
//
// Este ficheiro não depende do browser nem de bibliotecas: recebe os pontos
// das mãos e devolve gestos. Por isso pode ser testado com Node
// (scripts/test-two-hands.mjs).
//
// Os pontos chegam como vêm da câmara (sem espelho). Aqui o eixo horizontal
// é espelhado, para que mexer a mão para a TUA direita seja "x a aumentar".

export type Point = { x: number; y: number; z?: number };

// open: palma aberta | fist: punho | pinch: pinça (polegar + indicador, com
// os outros dedos esticados) | point: só o indicador esticado | other: o resto
export type HandPose = "open" | "fist" | "pinch" | "point" | "other";

export type Side = "left" | "right";

export type SwipeDirection = "left" | "right";

// Uma mão tal como o MediaPipe a devolve. "label" é "Left" ou "Right".
export type HandReading = { label?: string; landmarks: Point[] };

export type SidedHand = { side: Side; landmarks: Point[] };

export type TwoHandConfig = {
  // Qual das mãos controla o cursor (a outra dá os comandos)
  cursorHand: Side;
  // Trocar a esquerda com a direita, se o browser/câmara as trouxer invertidas
  swapHandedness: boolean;

  // Dedos e pinça
  extendedRatio: number;
  pinchEnter: number;
  pinchExit: number;
  stableFrames: number;
  missingFrames: number;

  // Zona da imagem da câmara que corresponde ao ecrã inteiro
  areaLeft: number;
  areaRight: number;
  areaTop: number;
  areaBottom: number;

  // Filtro do cursor (One Euro): menos tremor com a mão parada, sem atraso
  // quando a mão se mexe depressa
  cursorMinCutoff: number;
  cursorBeta: number;
  cursorDerivCutoff: number;

  // Clique: duas pinças curtas
  tapMinMs: number;
  tapMaxMs: number;
  doubleTapGapMs: number;
  tapMoveTolerance: number;

  // Scroll: pinça mantida
  scrollHoldMs: number;
  scrollDeadzone: number;

  // Deslize (mão dos comandos)
  swipeDistance: number;
  swipeWindowMs: number;
  swipeVerticalLimit: number;
  swipeCooldownMs: number;

  // Duas mãos
  spreadDistance: number;
  spreadMinEachMove: number;
  spreadWindowMs: number;
  spreadCooldownMs: number;
  zoomMinStart: number;
  zoomMinFactor: number;
  zoomMaxFactor: number;
  resetHoldMs: number;
  resetCooldownMs: number;
  // Depois de um gesto de duas mãos, não se aceitam deslizes nem cliques
  quietAfterTwoHandMs: number;
};

export const DEFAULT_TWO_HAND_CONFIG: TwoHandConfig = {
  cursorHand: "right",
  swapHandedness: false,

  extendedRatio: 1.15,
  pinchEnter: 0.3,
  pinchExit: 0.5,
  stableFrames: 3,
  missingFrames: 4,

  areaLeft: 0.18,
  areaRight: 0.82,
  areaTop: 0.15,
  areaBottom: 0.85,

  cursorMinCutoff: 1.0,
  cursorBeta: 12,
  cursorDerivCutoff: 1.0,

  tapMinMs: 60,
  tapMaxMs: 550,
  doubleTapGapMs: 700,
  tapMoveTolerance: 0.06,

  scrollHoldMs: 280,
  scrollDeadzone: 0.004,

  swipeDistance: 0.22,
  swipeWindowMs: 450,
  swipeVerticalLimit: 0.6,
  swipeCooldownMs: 1000,

  spreadDistance: 0.28,
  spreadMinEachMove: 0.07,
  spreadWindowMs: 700,
  spreadCooldownMs: 2000,
  zoomMinStart: 0.08,
  zoomMinFactor: 0.25,
  zoomMaxFactor: 4,
  resetHoldMs: 1000,
  resetCooldownMs: 1500,
  quietAfterTwoHandMs: 900,
};

// Índices dos pontos da mão (https://ai.google.dev/edge/mediapipe)
const WRIST = 0;
const THUMB_TIP = 4;
const INDEX_MCP = 5;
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

function clamp01(value: number): number {
  return Math.max(0, Math.min(1, value));
}

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

function distance(a: Point, b: Point): number {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

// ---------------------------------------------------------
// Filtro One Euro
//
// Suaviza muito quando o movimento é lento (tira o tremor) e pouco quando
// é rápido (não atrasa). Os tempos vêm em milissegundos.
// ---------------------------------------------------------

export function createOneEuro(
  minCutoff: number,
  beta: number,
  derivCutoff: number,
) {
  let prevX: number | null = null;
  let prevDx = 0;
  let prevT = 0;

  const alpha = (cutoff: number, dt: number) => {
    const tau = 1 / (2 * Math.PI * cutoff);

    return 1 / (1 + tau / dt);
  };

  return {
    filter(x: number, t: number): number {
      if (prevX === null) {
        prevX = x;
        prevT = t;
        prevDx = 0;

        return x;
      }

      const dt = Math.max((t - prevT) / 1000, 0.001);

      const dx = (x - prevX) / dt;

      prevDx += (dx - prevDx) * alpha(derivCutoff, dt);

      const cutoff = minCutoff + beta * Math.abs(prevDx);

      prevX += (x - prevX) * alpha(cutoff, dt);
      prevT = t;

      return prevX;
    },

    reset() {
      prevX = null;
      prevDx = 0;
    },
  };
}

// ---------------------------------------------------------
// Qual é a esquerda e qual é a direita
//
// O MediaPipe diz "Left"/"Right" para cada mão. Se só se vê uma mão, é nessa
// etiqueta que se confia. Se se vêem duas e as etiquetas são diferentes,
// também. Se forem iguais (acontece), decide a posição: a que está mais à
// esquerda no ecrã é a esquerda.
// ---------------------------------------------------------

function mirroredCenterX(landmarks: Point[]): number {
  let sum = 0;

  for (const index of PALM_POINTS) {
    sum += landmarks[index].x;
  }

  return 1 - sum / PALM_POINTS.length;
}

export function assignSides(
  readings: HandReading[],
  swapHandedness = false,
): SidedHand[] {
  const hands = readings
    .filter((reading) => reading.landmarks && reading.landmarks.length >= 21)
    .slice(0, 2);

  const sideOf = (label?: string): Side | null => {
    const text = (label ?? "").toLowerCase();

    if (text !== "left" && text !== "right") {
      return null;
    }

    const side: Side = text === "left" ? "left" : "right";

    if (!swapHandedness) {
      return side;
    }

    return side === "left" ? "right" : "left";
  };

  if (hands.length === 0) {
    return [];
  }

  if (hands.length === 1) {
    const only = hands[0];

    const side =
      sideOf(only.label) ??
      (mirroredCenterX(only.landmarks) < 0.5 ? "left" : "right");

    return [{ side, landmarks: only.landmarks }];
  }

  const [a, b] = hands;

  const sideA = sideOf(a.label);
  const sideB = sideOf(b.label);

  if (sideA && sideB && sideA !== sideB) {
    return [
      { side: sideA, landmarks: a.landmarks },
      { side: sideB, landmarks: b.landmarks },
    ];
  }

  const [first, second] =
    mirroredCenterX(a.landmarks) <= mirroredCenterX(b.landmarks)
      ? [a, b]
      : [b, a];

  return [
    { side: "left", landmarks: first.landmarks },
    { side: "right", landmarks: second.landmarks },
  ];
}

// ---------------------------------------------------------
// Posição de uma mão
// ---------------------------------------------------------

export function classifyHand(
  lm: Point[],
  cfg: TwoHandConfig = DEFAULT_TWO_HAND_CONFIG,
  wasClose = false,
): { pose: HandPose; close: boolean } {
  const size = distance(lm[WRIST], lm[MIDDLE_MCP]);

  if (size < 1e-6) {
    return { pose: "other", close: false };
  }

  const extended = FINGERS.map(
    ([pip, tip]) =>
      distance(lm[tip], lm[WRIST]) >
      distance(lm[pip], lm[WRIST]) * cfg.extendedRatio,
  );

  const count = extended.filter(Boolean).length;

  const ratio = distance(lm[THUMB_TIP], lm[INDEX_TIP]) / size;

  // Histerese: é mais fácil manter a pinça do que começá-la
  const close = wasClose ? ratio < cfg.pinchExit : ratio < cfg.pinchEnter;

  // Pinça: polegar e indicador juntos, com algum dos outros dedos esticado
  if (close && (extended[1] || extended[2] || extended[3])) {
    return { pose: "pinch", close };
  }

  // Palma aberta: indicador, médio e pelo menos mais um esticados
  if (count >= 3 && extended[0] && extended[1]) {
    return { pose: "open", close };
  }

  if (count <= 1) {
    return { pose: extended[0] && count === 1 ? "point" : "fist", close };
  }

  return { pose: "other", close };
}

// ---------------------------------------------------------
// Acompanhamento de UMA mão (cada mão tem o seu, independente)
// ---------------------------------------------------------

export type HandFrame = {
  // Posição estável (só muda depois de algumas imagens seguidas)
  pose: HandPose;
  // Centro da palma e ponto de apontar (centro dos nós dos dedos), espelhados
  center: { x: number; y: number };
  knuckle: { x: number; y: number };
  // Meio entre a ponta do polegar e a do indicador, espelhado
  pinchPoint: { x: number; y: number };
  // Pinça fechada (sem esperar pela estabilização)
  pinching: boolean;
  // Há quanto tempo a pinça está fechada
  heldMs: number;
  // Acabou de se fazer uma pinça dupla
  doubleTap: boolean;
  // Deslocação vertical com a pinça mantida (positivo = a descer)
  scroll: number;
  // Deslize rápido com a palma aberta
  swipe: SwipeDirection | null;
};

function createHandTracker(cfg: TwoHandConfig) {
  let stable: HandPose | "none" = "none";
  let candidate: HandPose | "none" = "none";
  let candidateFrames = 0;
  let close = false;

  let hasHand = false;
  let missing = 0;
  let last: HandFrame | null = null;

  let pinchOn = false;
  let pinchStart = 0;
  let pinchStartKnuckle = { x: 0, y: 0 };
  let pinchScrolled = false;
  let pinchY: number | null = null;
  let taps: { t: number; x: number; y: number }[] = [];

  let history: { t: number; x: number; y: number }[] = [];
  let lastSwipeAt = -Infinity;

  function reset() {
    stable = "none";
    candidate = "none";
    candidateFrames = 0;
    close = false;
    hasHand = false;
    missing = 0;
    last = null;
    pinchOn = false;
    pinchScrolled = false;
    pinchY = null;
    taps = [];
    history = [];
  }

  function update(lm: Point[] | null, t: number): HandFrame | null {
    // ----- sem mão -----
    if (!lm || lm.length < 21) {
      if (!hasHand || !last) {
        return null;
      }

      missing += 1;

      // Falhas curtas da deteção não contam: mantém-se o estado
      if (missing < cfg.missingFrames) {
        last = { ...last, doubleTap: false, scroll: 0, swipe: null };

        return last;
      }

      reset();

      return null;
    }

    hasHand = true;
    missing = 0;

    // ----- posição -----
    const result = classifyHand(lm, cfg, close);

    close = result.close;

    const raw = result.pose;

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

    // ----- pontos úteis (com o eixo horizontal espelhado) -----
    let sumX = 0;
    let sumY = 0;

    for (const index of PALM_POINTS) {
      sumX += lm[index].x;
      sumY += lm[index].y;
    }

    const center = {
      x: 1 - sumX / PALM_POINTS.length,
      y: sumY / PALM_POINTS.length,
    };

    const knuckle = {
      x: 1 - (lm[INDEX_MCP].x + lm[MIDDLE_MCP].x) / 2,
      y: (lm[INDEX_MCP].y + lm[MIDDLE_MCP].y) / 2,
    };

    const pinchPoint = {
      x: 1 - (lm[THUMB_TIP].x + lm[INDEX_TIP].x) / 2,
      y: (lm[THUMB_TIP].y + lm[INDEX_TIP].y) / 2,
    };

    // ----- pinça: toques (para o clique duplo) -----
    const pinching = raw === "pinch";

    let heldMs = 0;
    let doubleTap = false;

    if (pinching) {
      if (!pinchOn) {
        pinchOn = true;
        pinchStart = t;
        pinchStartKnuckle = knuckle;
        pinchScrolled = false;
      }

      heldMs = t - pinchStart;
    } else if (pinchOn) {
      pinchOn = false;

      const duration = t - pinchStart;

      if (
        !pinchScrolled &&
        duration >= cfg.tapMinMs &&
        duration <= cfg.tapMaxMs
      ) {
        taps.push({
          t,
          x: pinchStartKnuckle.x,
          y: pinchStartKnuckle.y,
        });
      } else {
        // Pinça longa ou com scroll: não conta como toque
        taps = [];
      }
    }

    taps = taps.filter((tap) => t - tap.t <= cfg.doubleTapGapMs);

    if (taps.length >= 2) {
      const [first, second] = taps.slice(-2);

      if (
        Math.hypot(first.x - second.x, first.y - second.y) <=
        cfg.tapMoveTolerance
      ) {
        doubleTap = true;
        taps = [];
      } else {
        // A mão andou demais entre os dois toques: recomeça
        taps = [second];
      }
    }

    // ----- pinça mantida: scroll -----
    let scroll = 0;

    if (!pinching) {
      pinchY = null;
    } else if (stable === "pinch" && heldMs >= cfg.scrollHoldMs) {
      if (pinchY === null) {
        pinchY = pinchPoint.y;
      } else if (Math.abs(pinchPoint.y - pinchY) >= cfg.scrollDeadzone) {
        scroll = pinchPoint.y - pinchY;
        pinchY = pinchPoint.y;
        pinchScrolled = true;
      }
    }

    // ----- palma aberta: deslize -----
    let swipe: SwipeDirection | null = null;

    if (stable === "open") {
      history.push({ t, x: center.x, y: center.y });
      history = history.filter((point) => t - point.t <= cfg.swipeWindowMs);

      if (history.length >= 3) {
        const dx = center.x - history[0].x;
        const dy = center.y - history[0].y;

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
    } else {
      history = [];
    }

    last = {
      pose: stable === "none" ? raw : stable,
      center,
      knuckle,
      pinchPoint,
      pinching,
      heldMs,
      doubleTap,
      scroll,
      swipe,
    };

    // Enquanto a posição não estabiliza, não se aceitam gestos
    if (stable === "none") {
      last = { ...last, doubleTap: false, scroll: 0, swipe: null };
    }

    return last;
  }

  return { update, reset };
}

// ---------------------------------------------------------
// As duas mãos juntas
// ---------------------------------------------------------

export type FrameOutput = {
  // Posição de cada mão (null = não está à vista)
  left: HandPose | null;
  right: HandPose | null;
  // Cursor, de 0 a 1 (fração do ecrã). null = escondido.
  // hand: posição atual da mão, que continua a mexer durante a pinça
  cursor: {
    x: number;
    y: number;
    pinching: boolean;
    hand: { x: number; y: number };
  } | null;
  // Clique (pinça dupla da mão do cursor)
  click: boolean;
  // Scroll da mão do cursor (positivo = mão a descer)
  scroll: number;
  // Deslize da outra mão
  swipe: SwipeDirection | null;
  // Palmas abertas a afastar
  newChat: boolean;
  // Zoom com as duas mãos em pinça. factor = distância atual / distância
  // inicial (1 = sem mudança). ended = acabou de terminar.
  zoom: { active: boolean; factor: number; ended: boolean };
  // Os dois punhos mantidos
  resetZoom: boolean;
};

export function createTwoHandRecognizer(
  overrides: Partial<TwoHandConfig> = {},
) {
  const cfg: TwoHandConfig = { ...DEFAULT_TWO_HAND_CONFIG, ...overrides };

  const trackers = {
    left: createHandTracker(cfg),
    right: createHandTracker(cfg),
  };

  const filterX = createOneEuro(
    cfg.cursorMinCutoff,
    cfg.cursorBeta,
    cfg.cursorDerivCutoff,
  );

  const filterY = createOneEuro(
    cfg.cursorMinCutoff,
    cfg.cursorBeta,
    cfg.cursorDerivCutoff,
  );

  const commandSide: Side = cfg.cursorHand === "right" ? "left" : "right";

  let cursorPos: { x: number; y: number } | null = null;

  // Para não trocar a mão quando a etiqueta oscila com uma só mão à vista
  let lastSingle: { side: Side; x: number; y: number; t: number } | null =
    null;

  let spreadHistory: { t: number; dist: number; lx: number; rx: number }[] =
    [];
  let lastSpreadAt = -Infinity;

  let zoomActive = false;
  let zoomStartDist = 1;
  let zoomFactor = 1;

  let fistsSince: number | null = null;
  let resetArmed = true;
  let lastResetAt = -Infinity;

  let quietUntil = -Infinity;

  function resetCursor() {
    cursorPos = null;
    filterX.reset();
    filterY.reset();
  }

  function sidedHands(readings: HandReading[], t: number): SidedHand[] {
    const sided = assignSides(readings, cfg.swapHandedness);

    if (sided.length !== 1) {
      lastSingle = null;

      return sided;
    }

    const only = sided[0];

    const x = mirroredCenterX(only.landmarks);

    let sumY = 0;

    for (const index of PALM_POINTS) {
      sumY += only.landmarks[index].y;
    }

    const y = sumY / PALM_POINTS.length;

    if (
      lastSingle &&
      lastSingle.side !== only.side &&
      t - lastSingle.t <= 300 &&
      Math.hypot(x - lastSingle.x, y - lastSingle.y) < 0.15
    ) {
      // A etiqueta mudou mas a mão não saiu do sítio: é a mesma mão
      only.side = lastSingle.side;
    }

    lastSingle = { side: only.side, x, y, t };

    return sided;
  }

  function update(readings: HandReading[], t: number): FrameOutput {
    const sided = sidedHands(readings, t);

    const left = trackers.left.update(
      sided.find((hand) => hand.side === "left")?.landmarks ?? null,
      t,
    );

    const right = trackers.right.update(
      sided.find((hand) => hand.side === "right")?.landmarks ?? null,
      t,
    );

    const cursorFrame = cfg.cursorHand === "right" ? right : left;
    const commandFrame = commandSide === "right" ? right : left;

    let newChat = false;
    let resetZoom = false;
    let zoomEnded = false;

    // ----- zoom: as duas mãos em pinça -----
    // Começa quando as duas posições estão estáveis em pinça, mas acaba logo
    // que uma das pinças se abre (sem esperar pela estabilização), para o
    // factor não tremer ao largar.
    const bothPinchStable =
      !!left && !!right && left.pose === "pinch" && right.pose === "pinch";

    const bothPinchRaw = !!left && !!right && left.pinching && right.pinching;

    if (left && right && bothPinchRaw) {
      const dist = distance(left.pinchPoint, right.pinchPoint);

      if (!zoomActive) {
        if (bothPinchStable && dist >= cfg.zoomMinStart) {
          zoomActive = true;
          zoomStartDist = dist;
          zoomFactor = 1;
        }
      } else {
        zoomFactor = clamp(
          dist / zoomStartDist,
          cfg.zoomMinFactor,
          cfg.zoomMaxFactor,
        );
      }
    } else if (zoomActive) {
      zoomActive = false;
      zoomEnded = true;
      quietUntil = t + cfg.quietAfterTwoHandMs;
    }

    // ----- palmas abertas a afastar: nova conversa -----
    const bothOpen = !!left && !!right && left.pose === "open" && right.pose === "open";

    if (bothOpen && left && right) {
      const [lo, hi] =
        left.center.x <= right.center.x
          ? [left.center, right.center]
          : [right.center, left.center];

      const dist = distance(left.center, right.center);

      spreadHistory.push({ t, dist, lx: lo.x, rx: hi.x });
      spreadHistory = spreadHistory.filter(
        (entry) => t - entry.t <= cfg.spreadWindowMs,
      );

      if (spreadHistory.length >= 3 && t - lastSpreadAt >= cfg.spreadCooldownMs) {
        const first = spreadHistory[0];

        if (
          dist - first.dist >= cfg.spreadDistance &&
          lo.x - first.lx <= -cfg.spreadMinEachMove &&
          hi.x - first.rx >= cfg.spreadMinEachMove
        ) {
          newChat = true;
          lastSpreadAt = t;
          spreadHistory = [];
          quietUntil = t + cfg.quietAfterTwoHandMs;
        }
      }
    } else {
      spreadHistory = [];
    }

    // ----- os dois punhos mantidos: repor o zoom -----
    const bothFists = !!left && !!right && left.pose === "fist" && right.pose === "fist";

    if (bothFists) {
      if (fistsSince === null) {
        fistsSince = t;
      }

      if (
        resetArmed &&
        t - fistsSince >= cfg.resetHoldMs &&
        t - lastResetAt >= cfg.resetCooldownMs
      ) {
        resetZoom = true;
        resetArmed = false;
        lastResetAt = t;
        quietUntil = t + cfg.quietAfterTwoHandMs;
      }
    } else {
      fistsSince = null;
      resetArmed = true;
    }

    const quiet = zoomActive || zoomEnded || newChat || resetZoom || t < quietUntil;

    // ----- cursor (mão do cursor) -----
    let cursor: FrameOutput["cursor"] = null;

    if (cursorFrame && cursorFrame.pose !== "fist" && !zoomActive) {
      if (cursorFrame.pinching && cursorPos) {
        // Durante a pinça o cursor fica parado, para o clique cair onde se apontou
      } else {
        const x = clamp01(
          (cursorFrame.knuckle.x - cfg.areaLeft) / (cfg.areaRight - cfg.areaLeft),
        );

        const y = clamp01(
          (cursorFrame.knuckle.y - cfg.areaTop) / (cfg.areaBottom - cfg.areaTop),
        );

        cursorPos = { x: filterX.filter(x, t), y: filterY.filter(y, t) };
      }

      if (cursorPos) {
        cursor = {
          x: cursorPos.x,
          y: cursorPos.y,
          pinching: cursorFrame.pinching,
          hand: {
            x: clamp01(
              (cursorFrame.knuckle.x - cfg.areaLeft) /
                (cfg.areaRight - cfg.areaLeft),
            ),
            y: clamp01(
              (cursorFrame.knuckle.y - cfg.areaTop) /
                (cfg.areaBottom - cfg.areaTop),
            ),
          },
        };
      }
    } else {
      resetCursor();
    }

    return {
      left: left ? left.pose : null,
      right: right ? right.pose : null,
      cursor,
      click: !!cursor && !quiet && !!cursorFrame && cursorFrame.doubleTap,
      scroll: !!cursor && !quiet && cursorFrame ? cursorFrame.scroll : 0,
      swipe: !quiet && commandFrame ? commandFrame.swipe : null,
      newChat,
      zoom: {
        active: zoomActive,
        factor: zoomFactor,
        ended: zoomEnded,
      },
      resetZoom,
    };
  }

  function reset() {
    trackers.left.reset();
    trackers.right.reset();
    resetCursor();
    lastSingle = null;
    spreadHistory = [];
    zoomActive = false;
    zoomFactor = 1;
    fistsSince = null;
    resetArmed = true;
    quietUntil = -Infinity;
  }

  return { update, reset };
}