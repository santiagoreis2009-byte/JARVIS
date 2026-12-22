// Cena 3D do cofre (Three.js): cada nota é uma estrela e cada ligação
// [[ ]] é uma linha.
//
// Esta classe não sabe nada de React. O componente KnowledgeGraph cria-a,
// diz-lhe o que mostrar (setData, setMode, setSelected...) e ela avisa
// quando alguém passa o rato ou clica numa estrela.
//
// Desempenho: as estrelas são um só InstancedMesh, os brilhos um só
// Points e as ligações um só LineSegments (3 chamadas de desenho para
// o cofre todo). Só desenha quando há alguma coisa a mudar, e pára por
// completo quando a vista não está visível.

import {
  AdditiveBlending,
  BufferAttribute,
  BufferGeometry,
  Color,
  DoubleSide,
  DynamicDrawUsage,
  IcosahedronGeometry,
  InstancedBufferAttribute,
  InstancedMesh,
  LineBasicMaterial,
  LineSegments,
  Mesh,
  MeshBasicMaterial,
  PerspectiveCamera,
  Points,
  PointsMaterial,
  RingGeometry,
  Scene,
  ShaderMaterial,
  Spherical,
  Vector3,
  WebGLRenderer,
} from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

import { categoryColor, hexToRgb } from "./categories";
import { computeLayout } from "./layout";
import type { LayoutMode, LayoutResult } from "./layout";

// =========================================================
// AFINAÇÃO
// =========================================================

const FOV = 55;

// Distância de enquadramento, em raios do mapa
const FIT = 2.35;

// Tamanho das estrelas: nota sem ligações .. a mais ligada
const STAR_MIN = 1.1;
const STAR_MAX = 3.7;

// O brilho à volta de cada estrela, em diâmetros da estrela
const GLOW_SIZE = 7.5;

// Quanto escurecem as notas que não estão em foco
const DIM = 0.2;

// Rotação lenta automática (a unidade é a do OrbitControls)
const AUTO_ROTATE_SPEED = 0.45;
const AUTO_ROTATE_RESUME_MS = 3500;

// Duração da mudança galáxia <-> cérebro e do voo até uma nota
const TRANSITION_MS = 1500;
const FLIGHT_MS = 900;

// Gestos: velocidade com que a palma aberta roda o mapa (rad/s)
// Quanto o mapa roda quando a mão arrasta um ecrã inteiro (radianos)
const DRAG_YAW = Math.PI * 1.5;
const DRAG_PITCH = Math.PI;

const ACCENT = hexToRgb("#bff6ff");

// =========================================================
// SOMBREADORES DO BRILHO
// =========================================================

const GLOW_VERTEX = /* glsl */ `
  attribute vec3 aColor;
  attribute float aSize;
  attribute float aAlpha;
  attribute float aPhase;

  uniform float uTime;
  uniform float uScale;

  varying vec3 vColor;
  varying float vAlpha;

  void main() {
    vec4 view = modelViewMatrix * vec4(position, 1.0);
    float pulse = 0.9 + 0.1 * sin(uTime * 1.4 + aPhase);

    gl_PointSize = min(aSize * pulse * uScale / max(-view.z, 1.0), 220.0);
    gl_Position = projectionMatrix * view;

    vColor = aColor;
    vAlpha = aAlpha;
  }
`;

const GLOW_FRAGMENT = /* glsl */ `
  varying vec3 vColor;
  varying float vAlpha;

  void main() {
    float distance = length(gl_PointCoord - vec2(0.5)) * 2.0;

    if (distance > 1.0) discard;

    float falloff = 1.0 - distance;
    float alpha = falloff * falloff * vAlpha;

    gl_FragColor = vec4(vColor * (0.55 + 0.9 * falloff), alpha);
  }
`;

// =========================================================
// TIPOS
// =========================================================

export type SceneNode = { id: string; category: string };
export type SceneEdge = { source: string; target: string };

export type SceneCallbacks = {
  // O rato passou para outra estrela (ou saiu de todas)
  onHover: (id: string | null) => void;
  // Clique numa estrela, ou no vazio (null)
  onSelect: (id: string | null) => void;
  // O browser tirou o WebGL à página
  onContextLost?: () => void;
};

type Flight = {
  start: number;
  // Se existirem, o ângulo de visão também muda durante o voo
  fromDirection?: Vector3;
  toDirection?: Vector3;
  fromTarget: Vector3;
  toTarget: Vector3;
  fromDistance: number;
  toDistance: number;
};

type Transition = {
  start: number;
  from: Float32Array;
  to: Float32Array;
};

function ease(t: number): number {
  return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
}

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

// =========================================================
// A CENA
// =========================================================

export class GalaxyScene {
  // Há WebGL neste browser?
  static isSupported(): boolean {
    try {
      const canvas = document.createElement("canvas");
      const gl = canvas.getContext("webgl2") ?? canvas.getContext("webgl");

      if (!gl) return false;

      gl.getExtension("WEBGL_lose_context")?.loseContext();

      return true;
    } catch {
      return false;
    }
  }

  private readonly container: HTMLElement;
  private readonly callbacks: SceneCallbacks;
  private readonly renderer: WebGLRenderer;
  private readonly canvas: HTMLCanvasElement;
  private readonly scene = new Scene();
  private readonly camera = new PerspectiveCamera(FOV, 1, 0.5, 6000);
  private readonly controls: OrbitControls;

  private readonly sphere = new IcosahedronGeometry(1, 2);
  private readonly coreMaterial = new MeshBasicMaterial({ color: 0xffffff });
  private readonly glowMaterial: ShaderMaterial;
  private readonly lineMaterial = new LineBasicMaterial({
    vertexColors: true,
    transparent: true,
    blending: AdditiveBlending,
    depthWrite: false,
  });
  private readonly ring: Mesh;
  private readonly dust: Points;

  private cores: InstancedMesh | null = null;
  private glow: Points | null = null;
  private lines: LineSegments | null = null;

  // Dados
  private ids: string[] = [];
  private categories: string[] = [];
  private degrees: number[] = [];
  private pairs: [number, number][] = [];
  private neighbors: number[][] = [];
  private indexOf = new Map<string, number>();
  private baseRadius = new Float32Array(0);
  private linear = new Float32Array(0);
  private srgb = new Float32Array(0);
  private positions = new Float32Array(0);
  private edgePositions = new Float32Array(0);
  private edgeColors = new Float32Array(0);
  private signature = "";

  // Disposição
  private mode: LayoutMode = "galaxy";
  private layouts: Partial<Record<LayoutMode, LayoutResult>> = {};
  private radius = 100;
  private transition: Transition | null = null;
  private flight: Flight | null = null;

  // Estado visual
  private selectedId: string | null = null;
  private matchIds: ReadonlySet<string> | null = null;
  private hidden: ReadonlySet<string> = new Set();
  private selected = -1;
  private hovered = -1;
  private matches: Set<number> | null = null;

  // Ciclo de desenho
  private active = false;
  private disposed = false;
  private dirty = true;
  private reducedMotion: boolean;
  private lastFrame = 0;
  private startedAt = performance.now();
  private pickPending = false;
  private lastPick = 0;

  // Interação
  private pointer = { x: 0, y: 0, inside: false };
  private press: { x: number; y: number; time: number } | null = null;
  private interacting = false;
  private resumeAt = 0;
  private uiZoom = 1;
  private inset = 0;
  private insetTarget = 0;
  private resizeObserver: ResizeObserver;

  // Objetos reutilizados (evitam lixo a cada fotograma)
  private readonly temp = new Vector3();
  private readonly offset = new Vector3();
  private readonly spherical = new Spherical();
  private readonly fromColor = new Color();

  constructor(
    container: HTMLElement,
    callbacks: SceneCallbacks,
    reducedMotion: boolean,
  ) {
    this.container = container;
    this.callbacks = callbacks;
    this.reducedMotion = reducedMotion;

    this.renderer = new WebGLRenderer({
      antialias: true,
      alpha: true,
      powerPreference: "high-performance",
    });

    this.renderer.setClearColor(0x000000, 0);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));

    this.canvas = this.renderer.domElement;
    this.canvas.className = "kg-canvas";
    container.appendChild(this.canvas);

    this.glowMaterial = new ShaderMaterial({
      uniforms: { uTime: { value: 0 }, uScale: { value: 1 } },
      vertexShader: GLOW_VERTEX,
      fragmentShader: GLOW_FRAGMENT,
      transparent: true,
      depthWrite: false,
      blending: AdditiveBlending,
    });

    this.controls = new OrbitControls(this.camera, this.canvas);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.07;
    this.controls.enablePan = false;
    this.controls.rotateSpeed = 0.6;
    this.controls.zoomSpeed = 0.9;
    this.controls.autoRotateSpeed = AUTO_ROTATE_SPEED;
    this.controls.autoRotate = !reducedMotion;

    this.controls.addEventListener("start", this.onControlsStart);
    this.controls.addEventListener("end", this.onControlsEnd);
    this.controls.addEventListener("change", this.markDirty);

    this.dust = this.createDust();
    this.scene.add(this.dust);

    this.ring = new Mesh(
      new RingGeometry(0.82, 1, 64),
      new MeshBasicMaterial({
        color: 0xbff6ff,
        transparent: true,
        opacity: 0.85,
        depthTest: false,
        side: DoubleSide,
      }),
    );
    this.ring.renderOrder = 10;
    this.ring.visible = false;
    this.scene.add(this.ring);

    this.canvas.dataset.gestureMap = "";
    this.canvas.addEventListener("pointermove", this.onPointerMove);
    this.canvas.addEventListener("pointerdown", this.onPointerDown);
    this.canvas.addEventListener("pointerup", this.onPointerUp);
    this.canvas.addEventListener("pointerleave", this.onPointerLeave);
    this.canvas.addEventListener("webglcontextlost", this.onContextLost);
    this.canvas.addEventListener("webglcontextrestored", this.markDirty);

    this.resizeObserver = new ResizeObserver(() => this.resize());
    this.resizeObserver.observe(container);

    this.resize();
    this.fitCamera();
    this.setActive(true);
  }

  // =======================================================
  // DADOS
  // =======================================================

  setData(nodes: SceneNode[], edges: SceneEdge[]) {
    const signature =
      nodes.map((node) => `${node.id}|${node.category}`).join("\n") +
      "\n#\n" +
      edges.map((edge) => `${edge.source}>${edge.target}`).join("\n");

    if (signature === this.signature) return;

    const hadData = this.ids.length > 0;

    this.signature = signature;
    this.clearData();

    this.ids = nodes.map((node) => node.id);
    this.categories = nodes.map((node) => node.category);
    this.indexOf = new Map(this.ids.map((id, index) => [id, index]));
    this.degrees = this.ids.map(() => 0);
    this.neighbors = this.ids.map(() => []);
    this.pairs = [];

    for (const edge of edges) {
      const a = this.indexOf.get(edge.source);
      const b = this.indexOf.get(edge.target);

      if (a === undefined || b === undefined || a === b) continue;

      this.pairs.push([a, b]);
      this.degrees[a] += 1;
      this.degrees[b] += 1;
      this.neighbors[a].push(b);
      this.neighbors[b].push(a);
    }

    const count = this.ids.length;
    const maxDegree = Math.max(1, ...this.degrees);

    this.baseRadius = new Float32Array(count);
    this.linear = new Float32Array(count * 3);
    this.srgb = new Float32Array(count * 3);

    for (let index = 0; index < count; index += 1) {
      const hex = categoryColor(this.categories[index]);
      const [r, g, b] = hexToRgb(hex);

      this.srgb.set([r, g, b], index * 3);

      this.fromColor.set(hex);
      this.linear.set(
        [this.fromColor.r, this.fromColor.g, this.fromColor.b],
        index * 3,
      );
    }

    this.layouts = {};

    const layout = this.layoutFor(this.mode);

    this.positions = new Float32Array(layout.positions);
    this.radius = Math.max(layout.radius, 30);

    // Cofres pequenos têm estrelas um pouco mais pequenas
    const unit = 0.6 + 0.4 * Math.min(1, this.radius / 140);

    for (let index = 0; index < count; index += 1) {
      const share = Math.sqrt(this.degrees[index] / maxDegree);

      this.baseRadius[index] = (STAR_MIN + (STAR_MAX - STAR_MIN) * share) * unit;
    }

    this.buildMeshes();
    this.resolveState();
    this.refresh();

    if (!hadData) {
      this.fitCamera();
    }
  }

  private layoutFor(mode: LayoutMode): LayoutResult {
    const cached = this.layouts[mode];

    if (cached) return cached;

    const result = computeLayout(mode, {
      ids: this.ids,
      categories: this.categories,
      degrees: this.degrees,
      edges: this.pairs,
    });

    this.layouts[mode] = result;

    return result;
  }

  private clearData() {
    this.transition = null;
    this.flight = null;

    if (this.cores) {
      this.scene.remove(this.cores);
      this.cores.dispose();
      this.cores = null;
    }

    if (this.glow) {
      this.scene.remove(this.glow);
      this.glow.geometry.dispose();
      this.glow = null;
    }

    if (this.lines) {
      this.scene.remove(this.lines);
      this.lines.geometry.dispose();
      this.lines = null;
    }
  }

  private buildMeshes() {
    const count = this.ids.length;

    if (count === 0) return;

    // Estrelas
    const cores = new InstancedMesh(this.sphere, this.coreMaterial, count);

    cores.instanceMatrix.setUsage(DynamicDrawUsage);
    cores.instanceColor = new InstancedBufferAttribute(
      new Float32Array(count * 3),
      3,
    );
    cores.instanceColor.setUsage(DynamicDrawUsage);
    cores.frustumCulled = false;

    const matrices = cores.instanceMatrix.array as Float32Array;

    for (let index = 0; index < count; index += 1) {
      matrices[index * 16 + 15] = 1;
    }

    this.cores = cores;
    this.scene.add(cores);

    // Brilho
    const geometry = new BufferGeometry();
    const position = new BufferAttribute(this.positions, 3);
    const phase = new Float32Array(count);

    position.setUsage(DynamicDrawUsage);

    for (let index = 0; index < count; index += 1) {
      phase[index] = (index * 2.399963) % (Math.PI * 2);
    }

    geometry.setAttribute("position", position);
    geometry.setAttribute(
      "aColor",
      new BufferAttribute(new Float32Array(count * 3), 3).setUsage(
        DynamicDrawUsage,
      ),
    );
    geometry.setAttribute(
      "aSize",
      new BufferAttribute(new Float32Array(count), 1).setUsage(
        DynamicDrawUsage,
      ),
    );
    geometry.setAttribute(
      "aAlpha",
      new BufferAttribute(new Float32Array(count), 1).setUsage(
        DynamicDrawUsage,
      ),
    );
    geometry.setAttribute("aPhase", new BufferAttribute(phase, 1));

    this.glow = new Points(geometry, this.glowMaterial);
    this.glow.frustumCulled = false;
    this.scene.add(this.glow);

    // Ligações
    if (this.pairs.length > 0) {
      const lines = new BufferGeometry();

      this.edgePositions = new Float32Array(this.pairs.length * 6);
      this.edgeColors = new Float32Array(this.pairs.length * 6);

      lines.setAttribute(
        "position",
        new BufferAttribute(this.edgePositions, 3).setUsage(DynamicDrawUsage),
      );
      lines.setAttribute(
        "color",
        new BufferAttribute(this.edgeColors, 3).setUsage(DynamicDrawUsage),
      );

      this.lines = new LineSegments(lines, this.lineMaterial);
      this.lines.frustumCulled = false;
      this.scene.add(this.lines);
    }
  }

  // Fundo de estrelas distantes, só para dar profundidade
  private createDust(): Points {
    const count = 700;
    const array = new Float32Array(count * 3);

    let seed = 1234567;

    const random = () => {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;

      return seed / 4294967296;
    };

    for (let index = 0; index < count; index += 1) {
      const distance = 1200 + random() * 1800;
      const theta = random() * Math.PI * 2;
      const phi = Math.acos(2 * random() - 1);

      array[index * 3] = distance * Math.sin(phi) * Math.cos(theta);
      array[index * 3 + 1] = distance * Math.cos(phi);
      array[index * 3 + 2] = distance * Math.sin(phi) * Math.sin(theta);
    }

    const geometry = new BufferGeometry();

    geometry.setAttribute("position", new BufferAttribute(array, 3));

    const points = new Points(
      geometry,
      new PointsMaterial({
        color: 0x7fb6ff,
        size: 1.4,
        sizeAttenuation: false,
        transparent: true,
        opacity: 0.5,
        depthWrite: false,
      }),
    );

    points.frustumCulled = false;

    return points;
  }

  // =======================================================
  // ESTADO VISUAL (selecionada, pesquisa, categorias)
  // =======================================================

  setSelected(id: string | null) {
    if (id === this.selectedId) return;

    this.selectedId = id;
    this.resolveState();
    this.refresh();
  }

  setMatches(ids: ReadonlySet<string> | null) {
    this.matchIds = ids && ids.size > 0 ? ids : null;
    this.resolveState();
    this.refresh();
  }

  setHiddenCategories(hidden: ReadonlySet<string>) {
    this.hidden = hidden;
    this.refresh();
  }

  // Os ids guardam-se como texto; os índices voltam a calcular-se
  // sempre que os dados mudam
  private resolveState() {
    this.selected =
      this.selectedId === null ? -1 : (this.indexOf.get(this.selectedId) ?? -1);

    if (this.matchIds === null) {
      this.matches = null;

      return;
    }

    const found = new Set<number>();

    for (const id of this.matchIds) {
      const index = this.indexOf.get(id);

      if (index !== undefined) found.add(index);
    }

    this.matches = found.size > 0 ? found : null;
  }

  private isHidden(index: number): boolean {
    return this.hidden.has(this.categories[index]);
  }

  // As notas em destaque: a selecionada e as ligadas a ela, ou as da pesquisa
  private focusSet(): Set<number> | null {
    if (this.selected >= 0) {
      return new Set([this.selected, ...this.neighbors[this.selected]]);
    }

    return this.matches;
  }

  private scaleOf(index: number): number {
    if (this.isHidden(index)) return 0;

    let scale = this.baseRadius[index];

    if (index === this.selected) {
      scale *= 1.9;
    } else if (index === this.hovered) {
      scale *= 1.5;
    } else if (this.matches?.has(index)) {
      scale *= 1.6;
    } else if (
      this.selected >= 0 &&
      this.neighbors[this.selected].includes(index)
    ) {
      scale *= 1.2;
    }

    return scale;
  }

  // Recalcula tudo o que depende do estado e pede um desenho
  private refresh() {
    this.writeMatrices();
    this.writeAppearance();
    this.writeEdgePositions();
    this.writeEdgeColors();
    this.markDirty();
  }

  private writeMatrices() {
    if (!this.cores) return;

    const array = this.cores.instanceMatrix.array as Float32Array;

    for (let index = 0; index < this.ids.length; index += 1) {
      const scale = this.scaleOf(index);
      const at = index * 16;

      array[at] = scale;
      array[at + 5] = scale;
      array[at + 10] = scale;
      array[at + 12] = this.positions[index * 3];
      array[at + 13] = this.positions[index * 3 + 1];
      array[at + 14] = this.positions[index * 3 + 2];
    }

    this.cores.instanceMatrix.needsUpdate = true;
  }

  private writeAppearance() {
    if (!this.cores || !this.glow) return;

    const focus = this.focusSet();
    const colors = this.cores.instanceColor?.array as Float32Array;

    // Com muitas notas os brilhos somam-se: ficam mais discretos
    const density = clamp(1.2 - this.ids.length * 0.0004, 0.4, 1);

    const glowColor = this.glow.geometry.getAttribute("aColor");
    const glowSize = this.glow.geometry.getAttribute("aSize");
    const glowAlpha = this.glow.geometry.getAttribute("aAlpha");

    for (let index = 0; index < this.ids.length; index += 1) {
      let factor = 1;
      let alpha = 0.7;

      if (this.isHidden(index)) {
        factor = 0;
        alpha = 0;
      } else if (focus && !focus.has(index)) {
        factor = DIM;
        alpha = 0.1;
      } else if (
        index === this.selected ||
        index === this.hovered ||
        this.matches?.has(index)
      ) {
        alpha = 1;
      }

      for (let channel = 0; channel < 3; channel += 1) {
        colors[index * 3 + channel] = this.linear[index * 3 + channel] * factor;

        glowColor.setComponent(index, channel, this.srgb[index * 3 + channel]);
      }

      glowSize.setX(index, this.baseRadius[index] * GLOW_SIZE);
      glowAlpha.setX(index, alpha * density);
    }

    if (this.cores.instanceColor) {
      this.cores.instanceColor.needsUpdate = true;
    }

    glowColor.needsUpdate = true;
    glowSize.needsUpdate = true;
    glowAlpha.needsUpdate = true;
  }

  private writeEdgePositions() {
    if (!this.lines) return;

    for (let edge = 0; edge < this.pairs.length; edge += 1) {
      const [a, b] = this.pairs[edge];
      const at = edge * 6;

      this.edgePositions[at] = this.positions[a * 3];
      this.edgePositions[at + 1] = this.positions[a * 3 + 1];
      this.edgePositions[at + 2] = this.positions[a * 3 + 2];
      this.edgePositions[at + 3] = this.positions[b * 3];
      this.edgePositions[at + 4] = this.positions[b * 3 + 1];
      this.edgePositions[at + 5] = this.positions[b * 3 + 2];
    }

    this.lines.geometry.getAttribute("position").needsUpdate = true;
  }

  private writeEdgeColors() {
    if (!this.lines) return;

    // Com muitas ligações cada uma tem de ser mais discreta
    const base = clamp(0.3 - this.pairs.length * 0.00004, 0.05, 0.3);

    for (let edge = 0; edge < this.pairs.length; edge += 1) {
      const [a, b] = this.pairs[edge];

      // As ligações das notas muito ligadas são mais discretas: no centro
      // do mapa somam-se e queimariam tudo para branco
      const crowd = (this.degrees[a] + this.degrees[b]) / 2;

      let strength = base * clamp(2.2 / Math.sqrt(Math.max(1, crowd)), 0.35, 1);
      let bright = false;

      if (this.isHidden(a) || this.isHidden(b)) {
        strength = 0;
      } else if (this.selected >= 0) {
        bright = a === this.selected || b === this.selected;
        strength = bright ? 0.95 : 0.04;
      } else if (this.matches) {
        strength = this.matches.has(a) && this.matches.has(b) ? 0.6 : 0.05;
      }

      for (let channel = 0; channel < 3; channel += 1) {
        const from = this.linear[a * 3 + channel];
        const to = this.linear[b * 3 + channel];

        // Cada ponta tem a cor da sua nota: a linha faz um degradê
        this.edgeColors[edge * 6 + channel] = bright
          ? (from + ACCENT[channel]) * 0.5 * strength
          : from * strength;

        this.edgeColors[edge * 6 + 3 + channel] = bright
          ? (to + ACCENT[channel]) * 0.5 * strength
          : to * strength;
      }
    }

    this.lines.geometry.getAttribute("color").needsUpdate = true;
  }

  // =======================================================
  // DISPOSIÇÃO: GALÁXIA <-> CÉREBRO
  // =======================================================

  setMode(mode: LayoutMode) {
    if (mode === this.mode) return;

    this.mode = mode;

    if (this.ids.length === 0) return;

    const target = this.layoutFor(mode);

    this.radius = Math.max(target.radius, 30);
    this.updateLimits();

    this.overview();

    if (this.reducedMotion) {
      this.positions.set(target.positions);
      this.refresh();

      return;
    }

    this.transition = {
      start: performance.now(),
      from: new Float32Array(this.positions),
      to: target.positions,
    };

    this.markDirty();
  }

  private stepTransition(now: number): boolean {
    if (!this.transition) return false;

    const { start, from, to } = this.transition;
    const t = clamp((now - start) / TRANSITION_MS, 0, 1);
    const eased = ease(t);

    for (let index = 0; index < this.positions.length; index += 1) {
      this.positions[index] = from[index] + (to[index] - from[index]) * eased;
    }

    this.writeMatrices();
    this.writeEdgePositions();

    const glowPosition = this.glow?.geometry.getAttribute("position");

    if (glowPosition) {
      glowPosition.needsUpdate = true;
    }

    if (t >= 1) {
      this.transition = null;
    }

    return true;
  }

  // =======================================================
  // CÂMARA
  // =======================================================

  private updateLimits() {
    this.controls.minDistance = Math.max(6, this.radius * 0.08);
    this.controls.maxDistance = Math.max(80, this.radius * 6);
  }

  // De onde se vê melhor cada disposição: a galáxia em perspetiva, o
  // cérebro de cima (para se verem os dois hemisférios lado a lado)
  private homeDirection(): Vector3 {
    return this.mode === "brain"
      ? new Vector3(0, 0.85, 0.53).normalize()
      : new Vector3(0, 0.6, 0.8).normalize();
  }

  // Enquadra o mapa inteiro
  fitCamera() {
    const distance = this.radius * FIT;

    this.controls.target.set(0, 0, 0);
    this.camera.position.copy(this.homeDirection().multiplyScalar(distance));

    this.updateLimits();
    this.controls.update();
    this.flight = null;
    this.markDirty();
  }

  // Volta a mostrar o mapa inteiro, a partir do ângulo "de casa"
  overview() {
    const current = this.camera.position.distanceTo(this.controls.target);
    const distance = this.radius * FIT;
    const home = this.homeDirection();

    if (this.reducedMotion) {
      this.controls.target.set(0, 0, 0);
      this.camera.position.copy(home.multiplyScalar(distance));
      this.markDirty();

      return;
    }

    this.flight = {
      start: performance.now(),
      fromDirection: this.camera.position
        .clone()
        .sub(this.controls.target)
        .normalize(),
      toDirection: home,
      fromTarget: this.controls.target.clone(),
      toTarget: new Vector3(0, 0, 0),
      fromDistance: current,
      toDistance: distance,
    };

    this.markDirty();
  }

  // Voa até uma nota
  focus(id: string) {
    const index = this.indexOf.get(id);

    if (index === undefined || this.isHidden(index)) return;

    const target = new Vector3(
      this.positions[index * 3],
      this.positions[index * 3 + 1],
      this.positions[index * 3 + 2],
    );

    const current = this.camera.position.distanceTo(this.controls.target);
    const distance = Math.max(
      this.controls.minDistance * 2,
      Math.min(current, this.radius * 0.9),
    );

    if (this.reducedMotion) {
      this.offset.copy(this.camera.position).sub(this.controls.target);
      this.offset.setLength(distance);
      this.controls.target.copy(target);
      this.camera.position.copy(target).add(this.offset);
      this.markDirty();

      return;
    }

    this.flight = {
      start: performance.now(),
      fromTarget: this.controls.target.clone(),
      toTarget: target,
      fromDistance: current,
      toDistance: distance,
    };

    this.markDirty();
  }

  private stepFlight(now: number): boolean {
    if (!this.flight) return false;

    const { start, fromTarget, toTarget, fromDistance, toDistance } =
      this.flight;

    const t = clamp((now - start) / FLIGHT_MS, 0, 1);
    const eased = ease(t);

    // Por defeito mantém o ângulo de visão em que a pessoa está
    const { fromDirection, toDirection } = this.flight;

    if (fromDirection && toDirection) {
      this.offset.lerpVectors(fromDirection, toDirection, eased);
    } else {
      this.offset.copy(this.camera.position).sub(this.controls.target);
    }

    this.offset.setLength(fromDistance + (toDistance - fromDistance) * eased);

    this.controls.target.lerpVectors(fromTarget, toTarget, eased);
    this.camera.position.copy(this.controls.target).add(this.offset);

    if (t >= 1) {
      this.flight = null;
    }

    return true;
  }

  // =======================================================
  // GESTOS (a pinça arrasta o mapa; o zoom das duas mãos aproxima)
  // =======================================================

  // Arrastar com a pinça: dx e dy em fração do ecrã
  drag(dx: number, dy: number) {
    this.flight = null;
    this.resumeAt = performance.now() + AUTO_ROTATE_RESUME_MS;

    this.offset.copy(this.camera.position).sub(this.controls.target);
    this.spherical.setFromVector3(this.offset);

    this.spherical.theta -= dx * DRAG_YAW;
    this.spherical.phi = clamp(
      this.spherical.phi - dy * DRAG_PITCH,
      0.1,
      Math.PI - 0.1,
    );

    this.offset.setFromSpherical(this.spherical);
    this.camera.position.copy(this.controls.target).add(this.offset);
    this.markDirty();
  }

  // O cursor dos gestos realça a estrela por baixo dele, como o rato
  hoverAt(point: { x: number; y: number } | null) {
    if (!point && !this.pointer.inside) return;

    this.pointer.inside = point !== null;

    if (point) {
      this.pointer.x = point.x;
      this.pointer.y = point.y;
    }

    this.pickPending = true;
    this.markDirty();
  }

  // Clique por gestos: abre a estrela nesse ponto do ecrã
  selectAt(clientX: number, clientY: number) {
    // Ignora se o mapa não está à vista ou há outra coisa por cima
    if (document.elementFromPoint(clientX, clientY) !== this.canvas) return;

    const index = this.pickAt(clientX, clientY);

    this.callbacks.onSelect(index >= 0 ? this.ids[index] : null);
  }

  // Deixa livre o lado direito (onde abre o painel da nota): o mapa
  // desloca-se para a esquerda em vez de ficar tapado
  setRightInset(pixels: number) {
    this.insetTarget = Math.max(0, pixels);

    if (this.reducedMotion) {
      this.inset = this.insetTarget;
      this.applyInset();
    }

    this.markDirty();
  }

  private applyInset() {
    const width = this.container.clientWidth;
    const height = this.container.clientHeight;

    if (this.inset > 0.5 && width > 0 && height > 0) {
      this.camera.setViewOffset(width, height, this.inset / 2, 0, width, height);
    } else {
      this.camera.clearViewOffset();
    }
  }

  private stepInset(dt: number): boolean {
    if (Math.abs(this.insetTarget - this.inset) < 0.5) {
      if (this.inset !== this.insetTarget) {
        this.inset = this.insetTarget;
        this.applyInset();
      }

      return false;
    }

    this.inset += (this.insetTarget - this.inset) * Math.min(1, dt * 9);
    this.applyInset();

    return true;
  }

  // 1 = normal. O GestureControl muda este valor com as duas mãos.
  setUiZoom(zoom: number) {
    if (!Number.isFinite(zoom) || zoom <= 0 || zoom === this.uiZoom) return;

    const ratio = this.uiZoom / zoom;

    this.uiZoom = zoom;

    this.offset.copy(this.camera.position).sub(this.controls.target);
    this.offset.setLength(
      clamp(
        this.offset.length() * ratio,
        this.controls.minDistance,
        this.controls.maxDistance,
      ),
    );
    this.camera.position.copy(this.controls.target).add(this.offset);
    this.markDirty();
  }

  // =======================================================
  // RATO E TOQUE
  // =======================================================

  private onControlsStart = () => {
    this.interacting = true;
    this.flight = null;
    this.controls.autoRotate = false;
  };

  private onControlsEnd = () => {
    this.interacting = false;
    this.resumeAt = performance.now() + AUTO_ROTATE_RESUME_MS;
    this.markDirty();
  };

  private onPointerMove = (event: PointerEvent) => {
    this.pointer.x = event.clientX;
    this.pointer.y = event.clientY;
    this.pointer.inside = true;

    // Enquanto arrasta não há "hover"
    if (event.buttons === 0) {
      this.pickPending = true;
      this.markDirty();
    }
  };

  private onPointerDown = (event: PointerEvent) => {
    this.press = { x: event.clientX, y: event.clientY, time: event.timeStamp };
  };

  private onPointerUp = (event: PointerEvent) => {
    const press = this.press;

    this.press = null;

    if (!press) return;

    const moved = Math.hypot(event.clientX - press.x, event.clientY - press.y);

    // Um clique é um toque curto e sem arrastar
    if (moved > 5 || event.timeStamp - press.time > 600) return;

    const index = this.pickAt(event.clientX, event.clientY);

    this.callbacks.onSelect(index >= 0 ? this.ids[index] : null);
  };

  private onPointerLeave = () => {
    this.pointer.inside = false;
    this.press = null;

    if (this.hovered >= 0) {
      this.hovered = -1;
      this.callbacks.onHover(null);
      this.refresh();
    }
  };

  private onContextLost = (event: Event) => {
    event.preventDefault();
    this.callbacks.onContextLost?.();
  };

  // A estrela mais perto do ponteiro, medida em píxeis no ecrã
  private pickAt(clientX: number, clientY: number): number {
    if (this.ids.length === 0) return -1;

    const rect = this.canvas.getBoundingClientRect();

    if (rect.width === 0 || rect.height === 0) return -1;

    const px = clientX - rect.left;
    const py = clientY - rect.top;
    const focalLength = rect.height / (2 * Math.tan((FOV * Math.PI) / 360));

    this.camera.updateMatrixWorld();

    let best = -1;
    let bestScore = Infinity;

    for (let index = 0; index < this.ids.length; index += 1) {
      if (this.isHidden(index)) continue;

      this.temp.set(
        this.positions[index * 3],
        this.positions[index * 3 + 1],
        this.positions[index * 3 + 2],
      );

      const depth = this.camera.position.distanceTo(this.temp);

      this.temp.project(this.camera);

      if (this.temp.z < -1 || this.temp.z > 1) continue;

      const dx = (this.temp.x * 0.5 + 0.5) * rect.width - px;
      const dy = (-this.temp.y * 0.5 + 0.5) * rect.height - py;
      const distance = Math.hypot(dx, dy);

      const size = (this.baseRadius[index] * focalLength) / Math.max(depth, 1);
      const reach = Math.max(9, size * 1.3 + 4);

      if (distance > reach) continue;

      // Entre duas estrelas, a mais perto do ponteiro (e da câmara)
      const score = distance - size * 0.4 + depth * 0.001;

      if (score < bestScore) {
        bestScore = score;
        best = index;
      }
    }

    return best;
  }

  private updateHover() {
    this.pickPending = false;
    this.lastPick = performance.now();

    const index = this.pointer.inside
      ? this.pickAt(this.pointer.x, this.pointer.y)
      : -1;

    if (index === this.hovered) return;

    this.hovered = index;

    // Numa estrela, a inércia amortece depressa: assim fica quieta para o clique
    this.controls.dampingFactor = index >= 0 ? 0.3 : 0.07;

    this.canvas.style.cursor = index >= 0 ? "pointer" : "";
    this.callbacks.onHover(index >= 0 ? this.ids[index] : null);
    this.refresh();
  }

  // =======================================================
  // CICLO DE DESENHO
  // =======================================================

  private markDirty = () => {
    this.dirty = true;
  };

  setReducedMotion(reduced: boolean) {
    this.reducedMotion = reduced;
    this.controls.autoRotate = !reduced && !this.interacting;

    if (reduced) {
      this.glowMaterial.uniforms.uTime.value = 0;
    }

    this.markDirty();
  }

  // Liga ou desliga o desenho (a vista deixa de estar visível)
  setActive(active: boolean) {
    if (this.disposed || active === this.active) return;

    this.active = active;

    if (active) {
      this.lastFrame = performance.now();
      this.dirty = true;
      this.renderer.setAnimationLoop(this.frame);
    } else {
      this.renderer.setAnimationLoop(null);
    }
  }

  private frame = () => {
    const now = performance.now();
    const dt = Math.min(0.1, (now - this.lastFrame) / 1000);

    this.lastFrame = now;

    let busy = false;

    busy = this.stepTransition(now) || busy;
    busy = this.stepFlight(now) || busy;
    busy = this.stepInset(dt) || busy;

    // A rotação lenta pára com uma nota aberta e retoma depois de um tempo
    const resting =
      !this.reducedMotion &&
      !this.interacting &&
      this.selected < 0 &&
      this.hovered < 0 &&
      this.flight === null &&
      now >= this.resumeAt;

    this.controls.autoRotate = resting;

    const moved = this.controls.update(dt);

    if (!this.reducedMotion) {
      this.glowMaterial.uniforms.uTime.value =
        (now - this.startedAt) / 1000;

      busy = true;
    }

    // Com a câmara ainda a mexer (rotação ou inércia) e o rato parado, as
    // estrelas passam por baixo dele: volta a procurar de vez em quando
    if (
      this.pointer.inside &&
      (this.controls.autoRotate || moved || this.flight !== null) &&
      now - this.lastPick > 140
    ) {
      this.pickPending = true;
    }

    if (this.pickPending && this.flight === null) {
      this.updateHover();
    }

    if (!busy && !moved && !this.dirty) return;

    this.dirty = false;

    if (this.selected >= 0) {
      this.placeRing(now);
    } else {
      this.ring.visible = false;
    }

    this.renderer.render(this.scene, this.camera);
  };

  // O anel à volta da nota aberta, virado sempre para a câmara
  private placeRing(now: number) {
    const index = this.selected;
    const pulse = this.reducedMotion ? 1 : 1 + 0.06 * Math.sin(now / 280);
    const size = this.baseRadius[index] * 1.9 * 1.9 * pulse;

    this.ring.visible = !this.isHidden(index);
    this.ring.position.set(
      this.positions[index * 3],
      this.positions[index * 3 + 1],
      this.positions[index * 3 + 2],
    );
    this.ring.quaternion.copy(this.camera.quaternion);
    this.ring.scale.setScalar(size);
  }

  resize() {
    if (this.disposed) return;

    const width = Math.max(1, this.container.clientWidth);
    const height = Math.max(1, this.container.clientHeight);

    this.renderer.setSize(width, height, false);

    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();

    this.applyInset();

    // Tamanho em píxeis de um ponto com 1 unidade de diâmetro a 1 de distância
    this.glowMaterial.uniforms.uScale.value =
      this.renderer.domElement.height / (2 * Math.tan((FOV * Math.PI) / 360));

    this.markDirty();
  }

  // =======================================================
  // LIMPEZA
  // =======================================================

  dispose() {
    if (this.disposed) return;

    this.setActive(false);
    this.disposed = true;

    this.resizeObserver.disconnect();

    this.canvas.removeEventListener("pointermove", this.onPointerMove);
    this.canvas.removeEventListener("pointerdown", this.onPointerDown);
    this.canvas.removeEventListener("pointerup", this.onPointerUp);
    this.canvas.removeEventListener("pointerleave", this.onPointerLeave);
    this.canvas.removeEventListener("webglcontextlost", this.onContextLost);
    this.canvas.removeEventListener("webglcontextrestored", this.markDirty);

    this.controls.removeEventListener("start", this.onControlsStart);
    this.controls.removeEventListener("end", this.onControlsEnd);
    this.controls.removeEventListener("change", this.markDirty);
    this.controls.dispose();

    this.clearData();

    this.sphere.dispose();
    this.coreMaterial.dispose();
    this.glowMaterial.dispose();
    this.lineMaterial.dispose();

    this.ring.geometry.dispose();
    (this.ring.material as MeshBasicMaterial).dispose();

    this.dust.geometry.dispose();
    (this.dust.material as PointsMaterial).dispose();

    this.renderer.dispose();
    this.renderer.forceContextLoss();

    this.canvas.remove();
  }
}
