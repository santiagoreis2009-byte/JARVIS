import { useEffect, useRef, useState } from "react";

import "./GestureControl.css";
import { AIM_EVENT } from "../gestures/events";
import type { AimDetail } from "../gestures/events";
import { createRecognizer } from "../gestures/recognizer";
import type {
  GestureOutput,
  Pose,
  SwipeDirection,
} from "../gestures/recognizer";
import type { HandLandmarker } from "@mediapipe/tasks-vision";

type Status = "loading" | "ready" | "error";

type GestureControlProps = {
  onSwipe: (direction: SwipeDirection) => void;
  onClose: () => void;
};

// Ficheiros locais (public/mediapipe), preparados por scripts/setup-gestures.ps1.
// Nada é pedido à Internet quando os gestos estão a funcionar.
const WASM_PATH = "/mediapipe/wasm";
const MODEL_PATH = "/mediapipe/hand_landmarker.task";
const SETUP_HINT = "Corre scripts\\setup-gestures.ps1 na pasta do frontend.";

// Cerca de 20 leituras por segundo: chega para gestos e poupa o portátil
const FRAME_INTERVAL_MS = 50;

// Quanto o conteúdo anda por cada "altura da imagem" que a mão percorre
const SCROLL_GAIN = 2.2;

// Quanto tempo a mensagem "Deslize..." fica no painel
const FLASH_MS = 900;

// A imagem da câmara é 4:3 e o painel tem a mesma proporção
const PREVIEW_WIDTH = 224;
const PREVIEW_HEIGHT = 168;

// O que a pinça faz scroll: a conversa ou os painéis de histórico e memória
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

const POSE_LABEL: Record<Pose, string> = {
  none: "Sem mão à vista",
  open: "Palma aberta",
  fist: "Punho (pausa)",
  pinch: "Pinça (scroll)",
  other: "Mão detetada",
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

function GestureControl({ onSwipe, onClose }: GestureControlProps) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const swipeRef = useRef(onSwipe);

  const [status, setStatus] = useState<Status>("loading");
  const [message, setMessage] = useState("");
  const [label, setLabel] = useState("");

  // O efeito principal não deve reiniciar quando o Home muda de função
  useEffect(() => {
    swipeRef.current = onSwipe;
  }, [onSwipe]);

  useEffect(() => {
    const video = videoRef.current;
    const canvas = canvasRef.current;

    if (!video || !canvas) {
      return;
    }

    const context = canvas.getContext("2d");
    const recognizer = createRecognizer();

    let alive = true;
    let stream: MediaStream | null = null;
    let landmarker: HandLandmarker | null = null;
    let raf = 0;
    let flashTimer: ReturnType<typeof setTimeout> | null = null;
    let flashing = false;
    let shown = "";
    let pose: Pose = "none";
    let hadAim = false;
    let lastRun = 0;
    let lastVideoTime = -1;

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
        show(POSE_LABEL[pose]);
      }, FLASH_MS);
    };

    const sendAim = (detail: AimDetail) => {
      window.dispatchEvent(new CustomEvent<AimDetail>(AIM_EVENT, { detail }));
    };

    // Desliga a câmara e o modelo. Pode ser chamada mais do que uma vez.
    const release = () => {
      cancelAnimationFrame(raf);

      if (flashTimer) {
        clearTimeout(flashTimer);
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

      if (hadAim) {
        sendAim(null);
        hadAim = false;
      }
    };

    const fail = (error: unknown) => {
      release();
      setStatus("error");
      setMessage(describeError(error));
    };

    const draw = (
      points: { x: number; y: number }[] | null,
      current: Pose,
    ) => {
      if (!context) return;

      const { width, height } = canvas;

      context.clearRect(0, 0, width, height);

      if (!points) return;

      context.lineWidth = 2;
      context.lineCap = "round";
      context.strokeStyle = current === "pinch" ? "#ff8a3d" : "#00e5ff";

      context.beginPath();

      for (const [from, to] of CONNECTIONS) {
        context.moveTo(points[from].x * width, points[from].y * height);
        context.lineTo(points[to].x * width, points[to].y * height);
      }

      context.stroke();

      context.fillStyle = "#eafdff";

      for (const point of points) {
        context.beginPath();
        context.arc(point.x * width, point.y * height, 2.5, 0, Math.PI * 2);
        context.fill();
      }
    };

    const handle = (out: GestureOutput) => {
      pose = out.pose;

      if (!flashing) {
        show(POSE_LABEL[out.pose]);
      }

      // Mira: o orbe segue a palma aberta
      if (out.aim) {
        sendAim(out.aim);
        hadAim = true;
      } else if (hadAim) {
        sendAim(null);
        hadAim = false;
      }

      // Deslize: muda de vista
      if (out.swipe) {
        swipeRef.current(out.swipe);

        flash(
          out.swipe === "left"
            ? "Deslize para a esquerda"
            : "Deslize para a direita",
        );
      }

      // Pinça: scroll. Mão a descer = conteúdo a descer (como num ecrã tátil).
      if (out.scroll !== 0) {
        const target = document.querySelector<HTMLElement>(SCROLL_TARGETS);

        if (target) {
          target.scrollTop -= out.scroll * target.clientHeight * SCROLL_GAIN;
        }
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
        const points = result.landmarks[0] ?? null;
        const out = recognizer.update(points, now);

        draw(points, out.pose);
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
            numHands: 1,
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
        show(POSE_LABEL.none);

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

          <p className="gesture-hint">
            Palma aberta: o orbe segue a mão. Deslize rápido: muda de vista.
            Pinça: scroll. Punho: pausa.
          </p>
        </>
      )}
    </aside>
  );
}

export default GestureControl;