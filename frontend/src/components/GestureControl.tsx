import { useEffect, useRef, useState } from "react";

import "./GestureControl.css";
import {
  AIM_EVENT,
  DRAG_EVENT,
  HOVER_EVENT,
  TAP_EVENT,
} from "../gestures/events";
import type {
  AimDetail,
  DragDetail,
  PointDetail,
} from "../gestures/events";
import { assignSides, createTwoHandRecognizer } from "../gestures/twoHands";
import type {
  FrameOutput,
  HandPose,
  HandReading,
  Point,
  Side,
  SwipeDirection,
} from "../gestures/twoHands";
import type { HandLandmarker } from "@mediapipe/tasks-vision";

type Status = "loading" | "ready" | "error";

type GestureControlProps = {
  onSwipe: (direction: SwipeDirection) => void;
  onNewChat: () => void;
  onClose: () => void;
};

// Ficheiros locais (public/mediapipe), preparados por scripts/setup-gestures.ps1.
// Nada é pedido à Internet quando os gestos estão a funcionar.
const WASM_PATH = "/mediapipe/wasm";
const MODEL_PATH = "/mediapipe/hand_landmarker.task";
const SETUP_HINT = "Corre scripts\\setup-gestures.ps1 na pasta do frontend.";

// Qual das mãos controla o cursor ("right" = a direita). Para canhotos, "left".
const CURSOR_HAND: Side = "right";

// Se o cursor aparecer na mão errada, põe true: o browser/câmara trouxe a
// esquerda e a direita trocadas.
const SWAP_HANDEDNESS = false;

// Cerca de 20 leituras por segundo: chega para gestos e poupa o portátil
const FRAME_INTERVAL_MS = 50;

// Quanto o conteúdo anda por cada "altura da imagem" que a mão percorre
const SCROLL_GAIN = 2.2;

// Quanto a mão tem de andar em pinça para começar a arrastar (fração do
// ecrã). Abaixo disto é tremor, e a pinça pode ser um clique.
const DRAG_START = 0.025;

// Limites do zoom (1 = tamanho normal)
const ZOOM_MIN = 0.8;
const ZOOM_MAX = 1.8;

// Quanto tempo a mensagem do último gesto e o zoom ficam no ecrã
const FLASH_MS = 900;
const ZOOM_HUD_MS = 1200;

// A imagem da câmara é 4:3 e o painel tem a mesma proporção
const PREVIEW_WIDTH = 224;
const PREVIEW_HEIGHT = 168;

// O que o cursor consegue "clicar"
const CLICKABLE =
  'button, a[href], input, textarea, select, summary, label, [role="button"], [role="tab"]';

// Se o cursor não estiver sobre nada com scroll, faz scroll a isto
const SCROLL_TARGETS = ".chat-window, .memory-body, .hero";

// Ligações entre os 21 pontos da mão (para desenhar o esqueleto)
const CONNECTIONS: [number, number][] = [
  [0, 1],
  [1, 2],
  [2, 3],
  [3, 4],
  [0, 5],
  [5, 6],
  [6, 7],
  [7, 8],
  [5, 9],
  [9, 10],
  [10, 11],
  [11, 12],
  [9, 13],
  [13, 14],
  [14, 15],
  [15, 16],
  [13, 17],
  [17, 18],
  [18, 19],
  [19, 20],
  [0, 17],
];

const POSE_LABEL: Record<HandPose, string> = {
  open: "aberta",
  fist: "punho",
  pinch: "pinça",
  point: "a apontar",
  other: "outra",
};

// Falta algum ficheiro de preparação
class SetupError extends Error {}

// Em desenvolvimento, o Vite responde com a página inicial (e não com um
// erro) quando um ficheiro não existe: por isso também se confere o tipo.
async function assertModel(): Promise<void> {
  let response: Response;

  try {
    response = await fetch(MODEL_PATH, { method: "HEAD" });
  } catch {
    throw new SetupError("Não consegui aceder ao modelo de mãos.");
  }

  const type = response.headers.get("content-type") ?? "";

  if (!response.ok || type.includes("text/html")) {
    throw new SetupError(`Falta o modelo de mãos. ${SETUP_HINT}`);
  }
}

function describeError(error: unknown): string {
  if (error instanceof SetupError) {
    return error.message;
  }

  if (error instanceof DOMException) {
    switch (error.name) {
      case "NotAllowedError":
        return "Permissão da câmara recusada. Permite o acesso no ícone junto ao endereço do browser.";

      case "NotFoundError":
        return "Não encontrei nenhuma câmara.";

      case "NotReadableError":
        return "A câmara está a ser usada por outra aplicação.";
    }
  }

  const reason = error instanceof Error ? error.message : "erro desconhecido";

  return `Não consegui iniciar os gestos (${reason}). ${SETUP_HINT}`;
}

type Category = { categoryName?: string; displayName?: string };

// As mãos de um resultado do MediaPipe, com a etiqueta Left/Right de cada uma
// (o nome do campo mudou entre versões da biblioteca)
function readHands(result: unknown): HandReading[] {
  const raw = result as {
    landmarks?: Point[][];
    handedness?: Category[][];
    handednesses?: Category[][];
  };

  const labels = raw.handedness ?? raw.handednesses ?? [];

  return (raw.landmarks ?? []).map((landmarks, index) => ({
    landmarks,
    label: labels[index]?.[0]?.categoryName ?? labels[index]?.[0]?.displayName,
  }));
}

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

// O que está por baixo do cursor e se clica
function clickableAt(x: number, y: number): HTMLElement | null {
  const element = document.elementFromPoint(x, y);

  const target = element?.closest<HTMLElement>(CLICKABLE) ?? null;

  if (!target) {
    return null;
  }

  if (
    (target instanceof HTMLButtonElement ||
      target instanceof HTMLInputElement ||
      target instanceof HTMLTextAreaElement ||
      target instanceof HTMLSelectElement) &&
    target.disabled
  ) {
    return null;
  }

  return target;
}

// Se o cursor está sobre o mapa (um <canvas> que se arrasta e clica)
function isOnMap(x: number, y: number): boolean {
  return !!document.elementFromPoint(x, y)?.closest("[data-gesture-map]");
}

// A zona com scroll por baixo do cursor
function scrollableAt(x: number, y: number): HTMLElement | null {
  let element: Element | null = document.elementFromPoint(x, y);

  while (element && element !== document.documentElement) {
    if (element instanceof HTMLElement) {
      const overflow = getComputedStyle(element).overflowY;

      if (
        (overflow === "auto" || overflow === "scroll") &&
        element.scrollHeight > element.clientHeight
      ) {
        return element;
      }
    }

    element = element.parentElement;
  }

  return document.querySelector<HTMLElement>(SCROLL_TARGETS);
}

function ripple(x: number, y: number, hit: boolean) {
  const element = document.createElement("div");

  element.className = `gesture-ripple${hit ? "" : " miss"}`;
  element.style.left = `${x}px`;
  element.style.top = `${y}px`;

  element.addEventListener("animationend", () => element.remove());

  document.body.appendChild(element);
}

function GestureControl({ onSwipe, onNewChat, onClose }: GestureControlProps) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const cursorRef = useRef<HTMLDivElement>(null);
  const swipeRef = useRef(onSwipe);
  const newChatRef = useRef(onNewChat);

  const [status, setStatus] = useState<Status>("loading");
  const [message, setMessage] = useState("");
  const [label, setLabel] = useState("");
  const [zoomHud, setZoomHud] = useState<number | null>(null);

  // O efeito principal não deve reiniciar quando o Home muda de função
  useEffect(() => {
    swipeRef.current = onSwipe;
    newChatRef.current = onNewChat;
  }, [onSwipe, onNewChat]);

  useEffect(() => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    const cursorEl = cursorRef.current;

    if (!video || !canvas || !cursorEl) {
      return;
    }

    const context = canvas.getContext("2d");

    const recognizer = createTwoHandRecognizer({
      cursorHand: CURSOR_HAND,
      swapHandedness: SWAP_HANDEDNESS,
    });

    let alive = true;
    let stream: MediaStream | null = null;
    let landmarker: HandLandmarker | null = null;
    let raf = 0;
    let flashTimer: ReturnType<typeof setTimeout> | null = null;
    let hudTimer: ReturnType<typeof setTimeout> | null = null;
    let flashing = false;
    let shown = "";
    let hadAim = false;
    let hovered: HTMLElement | null = null;
    let lastRun = 0;
    let lastVideoTime = -1;

    // Última posição da mão enquanto a pinça está fechada sobre o mapa
    let grab: { x: number; y: number; moving: boolean } | null = null;

    let zoom = 1;
    let zoomBase: number | null = null;
    let hudValue: number | null = null;

    // Só atualiza o ecrã quando o texto muda (a leitura corre a 20 por segundo)
    const show = (text: string) => {
      if (text !== shown) {
        shown = text;
        setLabel(text);
      }
    };

    const flash = (text: string) => {
      flashing = true;
      show(text);

      if (flashTimer) {
        clearTimeout(flashTimer);
      }

      flashTimer = setTimeout(() => {
        flashing = false;
      }, FLASH_MS);
    };

    const sendAim = (detail: AimDetail) => {
      window.dispatchEvent(new CustomEvent<AimDetail>(AIM_EVENT, { detail }));
    };

    const sendPoint = (name: string, detail: PointDetail | null) => {
      window.dispatchEvent(new CustomEvent(name, { detail }));
    };

    // Só arrasta com a pinça fechada: ao abrir a mão, o mapa fica onde está
    const dragMap = (cursor: NonNullable<FrameOutput["cursor"]>) => {
      const onMap = isOnMap(
        cursor.x * window.innerWidth,
        cursor.y * window.innerHeight,
      );

      if (!cursor.pinching || !onMap) {
        grab = null;
        return;
      }

      const { x, y } = cursor.hand;

      if (!grab) {
        grab = { x, y, moving: false };
        return;
      }

      const dx = x - grab.x;
      const dy = y - grab.y;

      if (!grab.moving && Math.hypot(dx, dy) < DRAG_START) return;

      grab = { x, y, moving: true };

      window.dispatchEvent(
        new CustomEvent<DragDetail>(DRAG_EVENT, { detail: { dx, dy } }),
      );
    };

    const setHover = (target: HTMLElement | null) => {
      if (target === hovered) return;

      hovered?.removeAttribute("data-gesture-hover");
      target?.setAttribute("data-gesture-hover", "true");

      hovered = target;
    };

    const showHud = (percent: number) => {
      if (percent !== hudValue) {
        hudValue = percent;
        setZoomHud(percent);
      }

      if (hudTimer) {
        clearTimeout(hudTimer);
      }

      hudTimer = setTimeout(() => {
        hudValue = null;
        setZoomHud(null);
      }, ZOOM_HUD_MS);
    };

    // O zoom aumenta o texto das conversas e, no modo holo, o orbe
    const applyZoom = (value: number) => {
      zoom = clamp(value, ZOOM_MIN, ZOOM_MAX);

      document.documentElement.style.setProperty("--ui-zoom", zoom.toFixed(3));

      showHud(Math.round(zoom * 100));
    };

    // Desliga a câmara e o modelo. Pode ser chamada mais do que uma vez.
    const release = () => {
      cancelAnimationFrame(raf);

      if (flashTimer) {
        clearTimeout(flashTimer);
      }

      if (hudTimer) {
        clearTimeout(hudTimer);
      }

      if (stream) {
        stream.getTracks().forEach((track) => track.stop());
      }

      stream = null;

      try {
        landmarker?.close();
      } catch {
        // já estava fechado
      }

      landmarker = null;
      video.srcObject = null;

      cursorEl.classList.remove("visible", "pinching");

      setHover(null);

      document
        .querySelectorAll(".gesture-ripple")
        .forEach((node) => node.remove());

      document.documentElement.style.removeProperty("--ui-zoom");

      if (hadAim) {
        sendAim(null);
        hadAim = false;
      }

      grab = null;
      sendPoint(HOVER_EVENT, null);
    };

    const fail = (error: unknown) => {
      release();
      setStatus("error");
      setMessage(describeError(error));
    };

    const draw = (readings: HandReading[], out: FrameOutput) => {
      if (!context) return;

      const { width, height } = canvas;

      context.clearRect(0, 0, width, height);

      context.lineWidth = 2;
      context.lineCap = "round";

      for (const hand of assignSides(readings, SWAP_HANDEDNESS)) {
        const pose = hand.side === "right" ? out.right : out.left;

        const color =
          pose === "pinch"
            ? "#ff8a3d"
            : hand.side === CURSOR_HAND
              ? "#00e5ff"
              : "#a78bfa";

        context.strokeStyle = color;
        context.beginPath();

        for (const [from, to] of CONNECTIONS) {
          context.moveTo(
            hand.landmarks[from].x * width,
            hand.landmarks[from].y * height,
          );
          context.lineTo(
            hand.landmarks[to].x * width,
            hand.landmarks[to].y * height,
          );
        }

        context.stroke();

        context.fillStyle = "#eafdff";

        for (const point of hand.landmarks) {
          context.beginPath();
          context.arc(point.x * width, point.y * height, 2.5, 0, Math.PI * 2);
          context.fill();
        }
      }
    };

    const handle = (out: FrameOutput) => {
      const cursor = out.cursor;

      let x = 0;
      let y = 0;

      // ----- cursor virtual -----
      if (cursor) {
        x = cursor.x * window.innerWidth;
        y = cursor.y * window.innerHeight;

        cursorEl.style.transform = `translate3d(${x.toFixed(1)}px, ${y.toFixed(
          1,
        )}px, 0)`;

        cursorEl.classList.add("visible");
        cursorEl.classList.toggle("pinching", cursor.pinching);

        // Durante a pinça o cursor fica parado e o destaque também
        if (!cursor.pinching) {
          setHover(clickableAt(x, y));
        }

        sendPoint(HOVER_EVENT, { x, y });
        dragMap(cursor);

        // O orbe só segue a mão em modo pinça
        if (cursor.pinching) {
          sendAim(cursor.hand);
          hadAim = true;
        } else if (hadAim) {
          sendAim(null);
          hadAim = false;
        }
      } else {
        cursorEl.classList.remove("visible", "pinching");

        setHover(null);
        sendPoint(HOVER_EVENT, null);
        grab = null;

        if (hadAim) {
          sendAim(null);
          hadAim = false;
        }
      }

      // ----- clique: pinça dupla -----
      if (out.click && cursor) {
        const target = clickableAt(x, y);

        const onMap = !target && isOnMap(x, y);

        ripple(x, y, target !== null || onMap);

        if (onMap) {
          sendPoint(TAP_EVENT, { x, y });
        }

        if (target) {
          if (
            target instanceof HTMLInputElement ||
            target instanceof HTMLTextAreaElement ||
            target instanceof HTMLSelectElement
          ) {
            target.focus();
          } else {
            target.click();
          }
        }

        flash("Clique");
      }

      // ----- scroll: pinça mantida (na zona que está por baixo do cursor) -----
      if (out.scroll !== 0 && cursor && !isOnMap(x, y)) {
        const target = scrollableAt(x, y);

        if (target) {
          target.scrollTop -= out.scroll * target.clientHeight * SCROLL_GAIN;
        }
      }

      // ----- deslize da outra mão: muda de vista -----
      if (out.swipe) {
        swipeRef.current(out.swipe);

        flash(
          out.swipe === "left"
            ? "Deslize para a esquerda"
            : "Deslize para a direita",
        );
      }

      // ----- palmas abertas a afastar: nova conversa -----
      if (out.newChat) {
        newChatRef.current();

        flash("Nova conversa");
      }

      // ----- zoom: as duas mãos em pinça -----
      if (out.zoom.active) {
        if (zoomBase === null) {
          zoomBase = zoom;
        }

        applyZoom(zoomBase * out.zoom.factor);
      } else if (out.zoom.ended) {
        zoomBase = null;
      }

      // ----- dois punhos mantidos: repor o zoom -----
      if (out.resetZoom) {
        zoomBase = null;

        applyZoom(1);

        flash("Zoom reposto");
      }

      if (!flashing) {
        const right = out.right ? POSE_LABEL[out.right] : "—";
        const left = out.left ? POSE_LABEL[out.left] : "—";

        show(`D: ${right} · E: ${left}`);
      }
    };

    const tick = (now: number) => {
      raf = requestAnimationFrame(tick);

      const active = landmarker;

      if (!active || now - lastRun < FRAME_INTERVAL_MS) return;

      // Só quando há uma imagem nova da câmara
      if (video.readyState < 2 || video.currentTime === lastVideoTime) return;

      lastRun = now;
      lastVideoTime = video.currentTime;

      try {
        const result = active.detectForVideo(video, now);
        const readings = readHands(result);
        const out = recognizer.update(readings, now);

        draw(readings, out);
        handle(out);
      } catch (error) {
        fail(error);
      }
    };

    const start = async () => {
      try {
        await assertModel();

        // Carregado só agora: a biblioteca é pesada e só serve para isto
        const mediapipe = await import("@mediapipe/tasks-vision");

        const vision = await mediapipe.FilesetResolver.forVisionTasks(
          WASM_PATH,
        );

        const create = (delegate: "GPU" | "CPU") =>
          mediapipe.HandLandmarker.createFromOptions(vision, {
            baseOptions: { modelAssetPath: MODEL_PATH, delegate },
            runningMode: "VIDEO",
            numHands: 2,
            minHandDetectionConfidence: 0.6,
            minHandPresenceConfidence: 0.6,
            minTrackingConfidence: 0.5,
          });

        // GPU primeiro; se não der (sem WebGL, por exemplo), CPU
        let created: HandLandmarker;

        try {
          created = await create("GPU");
        } catch {
          created = await create("CPU");
        }

        if (!alive) {
          created.close();
          return;
        }

        landmarker = created;

        const media = await navigator.mediaDevices.getUserMedia({
          video: { width: { ideal: 320 }, height: { ideal: 240 } },
          audio: false,
        });

        if (!alive) {
          media.getTracks().forEach((track) => track.stop());
          return;
        }

        stream = media;
        video.srcObject = media;

        await video.play();

        if (!alive) return;

        setStatus("ready");
        show("D: — · E: —");

        raf = requestAnimationFrame(tick);
      } catch (error) {
        if (alive) {
          fail(error);
        }
      }
    };

    start();

    return () => {
      alive = false;
      release();
    };
  }, []);

  return (
    <>
      <aside className="gesture-card" aria-label="Controlo por gestos">
        <div className="gesture-head">
          <span className="gesture-title">
            <span className="gesture-dot" aria-hidden="true" />
            Câmara ligada
          </span>

          <button
            className="gesture-close"
            onClick={onClose}
            aria-label="Desligar os gestos e a câmara"
          >
            <svg
              width="14"
              height="14"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.4"
              strokeLinecap="round"
              aria-hidden="true"
            >
              <path d="M6 6l12 12M18 6L6 18" />
            </svg>
          </button>
        </div>

        <div className="gesture-view">
          <video ref={videoRef} className="gesture-video" muted playsInline />

          <canvas
            ref={canvasRef}
            className="gesture-canvas"
            width={PREVIEW_WIDTH}
            height={PREVIEW_HEIGHT}
          />

          {status !== "ready" && (
            <div
              className={`gesture-overlay${status === "error" ? " error" : ""}`}
              role={status === "error" ? "alert" : "status"}
            >
              {status === "error" ? message : "A iniciar a câmara e o modelo…"}
            </div>
          )}
        </div>

        {status === "ready" && (
          <>
            <p className="gesture-label">{label}</p>

            <details className="gesture-help">
              <summary>Ajuda dos gestos</summary>

              <p>
                <strong>Mão direita</strong> (a azul): move o cursor. Pinça
                dupla: clique. Pinça mantida: arrasta o mapa ou faz scroll.
                Punho: pausa.
              </p>

              <p>
                <strong>Mão esquerda</strong> (a roxo): deslize rápido muda de
                vista.
              </p>

              <p>
                <strong>As duas mãos</strong>: palmas abertas a afastar abrem
                uma nova conversa. As duas em pinça a afastar ou a juntar fazem
                zoom. Dois punhos mantidos repõem o zoom.
              </p>

              <p>Faz a pinça com os outros dedos esticados.</p>
            </details>
          </>
        )}
      </aside>

      {/* Fora do cartão: o cartão tem um desfoque que prenderia o cursor */}
      <div ref={cursorRef} className="gesture-cursor" aria-hidden="true">
        <span className="gesture-cursor-ring" />
      </div>

      {zoomHud !== null && (
        <div className="gesture-zoom-hud" role="status">
          Zoom {zoomHud}%
        </div>
      )}
    </>
  );
}

export default GestureControl;