// Posições das estrelas no espaço 3D: galáxia ou cérebro.
//
// São funções puras e determinísticas: a mesma nota fica sempre no mesmo
// sítio (a posição nasce do título), por isso atualizar o grafo não
// baralha o mapa.

import { CATEGORY_ORDER } from "./categories";

export type LayoutMode = "galaxy" | "brain";

export type LayoutInput = {
  ids: string[];
  categories: string[];
  // Quantas ligações tem cada nota
  degrees: number[];
  // Pares de índices (nota A, nota B)
  edges: [number, number][];
};

export type LayoutResult = {
  // x, y, z de cada nota, uma a seguir à outra
  positions: Float32Array;
  // Distância da nota mais afastada ao centro
  radius: number;
};

// =========================================================
// ALEATÓRIO COM SEMENTE
// =========================================================

function hash(text: string): number {
  let value = 2166136261;

  for (let index = 0; index < text.length; index += 1) {
    value ^= text.charCodeAt(index);
    value = Math.imul(value, 16777619);
  }

  return value >>> 0;
}

function seeded(seed: number): () => number {
  let state = seed >>> 0;

  return () => {
    state = (state + 0x6d2b79f5) >>> 0;

    let t = state;

    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);

    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// Valor entre -1 e 1, mais perto de 0 do que dos extremos
function bell(random: () => number): number {
  return (random() + random() + random() - 1.5) / 1.5;
}

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

// =========================================================
// TAMANHO E AFASTAMENTO
// =========================================================

// Um cofre pequeno ocupa menos espaço (e as estrelas ficam do tamanho certo)
export function worldRadius(count: number): number {
  return 28 + 112 * Math.min(1, Math.sqrt(count / 400));
}

// Afasta as estrelas que ficaram coladas umas às outras
function separate(positions: Float32Array, minDistance: number) {
  const count = positions.length / 3;

  if (count < 2) return;

  const limit = minDistance * minDistance;

  for (let pass = 0; pass < 3; pass += 1) {
    const grid = new Map<number, number[]>();

    const cellOf = (value: number) => Math.floor(value / minDistance);

    const keyOf = (x: number, y: number, z: number) =>
      (((x + 512) & 1023) << 20) | (((y + 512) & 1023) << 10) | ((z + 512) & 1023);

    for (let index = 0; index < count; index += 1) {
      const key = keyOf(
        cellOf(positions[index * 3]),
        cellOf(positions[index * 3 + 1]),
        cellOf(positions[index * 3 + 2]),
      );

      const cell = grid.get(key);

      if (cell) {
        cell.push(index);
      } else {
        grid.set(key, [index]);
      }
    }

    for (let a = 0; a < count; a += 1) {
      const cx = cellOf(positions[a * 3]);
      const cy = cellOf(positions[a * 3 + 1]);
      const cz = cellOf(positions[a * 3 + 2]);

      for (let dx = -1; dx <= 1; dx += 1) {
        for (let dy = -1; dy <= 1; dy += 1) {
          for (let dz = -1; dz <= 1; dz += 1) {
            const cell = grid.get(keyOf(cx + dx, cy + dy, cz + dz));

            if (!cell) continue;

            for (const b of cell) {
              if (b <= a) continue;

              let vx = positions[b * 3] - positions[a * 3];
              let vy = positions[b * 3 + 1] - positions[a * 3 + 1];
              let vz = positions[b * 3 + 2] - positions[a * 3 + 2];

              let squared = vx * vx + vy * vy + vz * vz;

              if (squared >= limit) continue;

              // Exatamente no mesmo sítio: escolhe uma direção
              if (squared < 1e-9) {
                const random = seeded(a * 7919 + b);

                vx = random() - 0.5;
                vy = random() - 0.5;
                vz = random() - 0.5;
                squared = vx * vx + vy * vy + vz * vz + 1e-9;
              }

              const distance = Math.sqrt(squared);
              const push = (minDistance - distance) / 2 / distance;

              positions[a * 3] -= vx * push;
              positions[a * 3 + 1] -= vy * push;
              positions[a * 3 + 2] -= vz * push;
              positions[b * 3] += vx * push;
              positions[b * 3 + 1] += vy * push;
              positions[b * 3 + 2] += vz * push;
            }
          }
        }
      }
    }
  }
}

function measure(positions: Float32Array): number {
  let farthest = 0;

  for (let index = 0; index < positions.length; index += 3) {
    farthest = Math.max(
      farthest,
      Math.hypot(positions[index], positions[index + 1], positions[index + 2]),
    );
  }

  return farthest;
}

// =========================================================
// GALÁXIA
// As notas mais ligadas ficam no centro (o "bojo"); as outras
// espalham-se em braços em espiral, um por categoria.
// =========================================================

const TWIST = 3.4;

function galaxy(input: LayoutInput): LayoutResult {
  const { ids, categories, degrees, edges } = input;
  const count = ids.length;
  const radius = worldRadius(count);
  const arms = CATEGORY_ORDER.length;

  // Posição de cada nota por ordem de ligações (0 = a mais ligada)
  const order = [...ids.keys()].sort(
    (a, b) => degrees[b] - degrees[a] || (ids[a] < ids[b] ? -1 : 1),
  );

  const rank = new Float32Array(count);

  order.forEach((index, position) => {
    rank[index] = count > 1 ? position / (count - 1) : 0;
  });

  const angle = new Float32Array(count);
  const distance = new Float32Array(count);
  const thickness = new Float32Array(count);
  const positions = new Float32Array(count * 3);

  for (let index = 0; index < count; index += 1) {
    const random = seeded(hash(ids[index]));

    const known = CATEGORY_ORDER.indexOf(categories[index]);
    const arm = known >= 0 ? known : hash(categories[index]) % arms;

    const fraction = 0.05 + 0.95 * Math.pow(rank[index], 0.6);

    distance[index] = clamp(
      radius * (fraction + 0.04 * bell(random)),
      radius * 0.03,
      radius,
    );

    const scatter = 0.22 + 0.5 * (1 - fraction);

    angle[index] =
      (arm * Math.PI * 2) / arms +
      (distance[index] / radius) * TWIST +
      scatter * bell(random);

    thickness[index] =
      radius * (0.03 + 0.1 * (1 - fraction) * (1 - fraction)) * bell(random);
  }

  // Notas ligadas aproximam-se em ângulo (sem se juntarem todas)
  const neighbors: number[][] = ids.map(() => []);

  for (const [a, b] of edges) {
    neighbors[a].push(b);
    neighbors[b].push(a);
  }

  const next = new Float32Array(count);

  for (let pass = 0; pass < 5; pass += 1) {
    for (let index = 0; index < count; index += 1) {
      const list = neighbors[index];

      if (list.length === 0) {
        next[index] = angle[index];
        continue;
      }

      let sin = 0;
      let cos = 0;

      for (const other of list) {
        sin += Math.sin(angle[other]);
        cos += Math.cos(angle[other]);
      }

      let difference = Math.atan2(sin, cos) - angle[index];

      while (difference > Math.PI) difference -= Math.PI * 2;
      while (difference < -Math.PI) difference += Math.PI * 2;

      next[index] = angle[index] + 0.2 * difference;
    }

    angle.set(next);
  }

  for (let index = 0; index < count; index += 1) {
    positions[index * 3] = distance[index] * Math.cos(angle[index]);
    positions[index * 3 + 1] = thickness[index];
    positions[index * 3 + 2] = distance[index] * Math.sin(angle[index]);
  }

  separate(positions, 2.4 + 2 * (radius / 140));

  return { positions, radius: measure(positions) };
}

// =========================================================
// CÉREBRO
// Dois hemisférios (esquerdo: tecnologia e conceitos; direito:
// conhecimento e projetos), cada um dividido em frente e trás.
// As notas ficam no "córtex"; as mais ligadas mais fundo.
// =========================================================

type Lobe = { side: number; half: number };

const LOBES: Record<string, Lobe> = {
  tecnologia: { side: -1, half: 1 },
  conceitos: { side: -1, half: -1 },
  conhecimento: { side: 1, half: 1 },
  projetos: { side: 1, half: -1 },
};

const GOLDEN_ANGLE = 2.399963229728653;

function lobeOf(category: string): Lobe {
  const known = LOBES[category];

  if (known) return known;

  const seed = hash(category);

  return { side: seed & 1 ? 1 : -1, half: seed & 2 ? 1 : -1 };
}

function brain(input: LayoutInput): LayoutResult {
  const { ids, categories, degrees } = input;
  const count = ids.length;
  const radius = worldRadius(count);

  const rx = radius * 0.4;
  const ry = radius * 0.46;
  const rz = radius * 0.68;
  const gap = radius * 0.04;

  const maxDegree = Math.max(1, ...degrees);

  // As notas de cada lóbulo, ordenadas pelo título (espalha-as por igual)
  const groups = new Map<string, number[]>();

  ids.forEach((_, index) => {
    const lobe = lobeOf(categories[index]);
    const key = `${lobe.side}:${lobe.half}`;
    const list = groups.get(key);

    if (list) {
      list.push(index);
    } else {
      groups.set(key, [index]);
    }
  });

  const positions = new Float32Array(count * 3);

  for (const [key, members] of groups) {
    const [side, half] = key.split(":").map(Number);

    members.sort((a, b) => hash(ids[a]) - hash(ids[b]));

    members.forEach((index, order) => {
      const random = seeded(hash(ids[index]));

      const t = (order + 0.5) / members.length;
      const cosPolar = 0.98 - 0.96 * t;
      const sinPolar = Math.sqrt(1 - cosPolar * cosPolar);
      const phi = order * GOLDEN_ANGLE;

      let dx = sinPolar * Math.cos(phi);
      const dy = sinPolar * Math.sin(phi);
      const dz = half * cosPolar;

      // A face de dentro de cada hemisfério é achatada, como no cérebro
      if (dx * side < 0) {
        dx *= 0.3;
      }

      const fold = 1 + 0.045 * Math.sin(6 * phi + 9 * cosPolar);
      const hub = Math.sqrt(degrees[index] / maxDegree);

      const depth = clamp(0.9 + 0.08 * bell(random) - 0.55 * hub, 0.25, 1.02);

      positions[index * 3] = side * (rx + gap) + rx * dx * depth * fold;
      positions[index * 3 + 1] = ry * dy * depth * fold;
      positions[index * 3 + 2] = rz * dz * depth * fold;
    });
  }

  separate(positions, 2.4 + 2 * (radius / 140));

  return { positions, radius: measure(positions) };
}

export function computeLayout(
  mode: LayoutMode,
  input: LayoutInput,
): LayoutResult {
  return mode === "brain" ? brain(input) : galaxy(input);
}
