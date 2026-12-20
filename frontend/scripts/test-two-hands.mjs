// Testes da lógica dos gestos com as duas mãos, com mãos "desenhadas" à mão
// (sem câmara).
//
//   node scripts/test-two-hands.mjs
//
// Precisa de Node 22.18 ou mais recente (lê TypeScript diretamente).

import {
  assignSides,
  classifyHand,
  createOneEuro,
  createTwoHandRecognizer,
  DEFAULT_TWO_HAND_CONFIG,
} from "../src/gestures/twoHands.ts";

let failures = 0;

function check(name, condition) {
  console.log(condition ? "OK    " : "FALHOU", name);

  if (!condition) {
    failures += 1;
  }
}

function near(value, expected, tolerance) {
  return Math.abs(value - expected) <= tolerance;
}

// ---------------------------------------------------------
// Mãos sintéticas: 21 pontos, com os dedos a apontar para cima.
// (cx, cy) é o centro aproximado, em coordenadas da câmara (sem espelho).
// ---------------------------------------------------------

function hand(pose, cx = 0.5, cy = 0.5) {
  const lm = Array.from({ length: 21 }, () => ({ x: cx, y: cy }));

  lm[0] = { x: cx, y: cy + 0.2 };

  const mcpX = [cx - 0.04, cx, cx + 0.04, cx + 0.08];
  const mcpY = [cy + 0.06, cy + 0.05, cy + 0.06, cy + 0.08];

  const fingers = {
    open: ["up", "up", "up", "up"],
    fist: ["curl", "curl", "curl", "curl"],
    pinch: ["curl", "up", "up", "up"],
    point: ["up", "curl", "curl", "curl"],
    other: ["up", "curl", "curl", "up"],
  }[pose];

  for (let finger = 0; finger < 4; finger += 1) {
    const base = 5 + finger * 4;
    const x = mcpX[finger];
    const y = mcpY[finger];

    lm[base] = { x, y };

    if (fingers[finger] === "up") {
      lm[base + 1] = { x, y: y - 0.09 };
      lm[base + 2] = { x, y: y - 0.15 };
      lm[base + 3] = { x, y: y - 0.2 };
    } else {
      lm[base + 1] = { x, y: y - 0.07 };
      lm[base + 2] = { x, y: y - 0.03 };
      lm[base + 3] = { x, y: y + 0.01 };
    }
  }

  lm[1] = { x: cx - 0.05, y: cy + 0.15 };
  lm[2] = { x: cx - 0.09, y: cy + 0.1 };
  lm[3] = { x: cx - 0.12, y: cy + 0.06 };
  lm[4] = { x: cx - 0.14, y: cy + 0.02 };

  if (pose === "fist" || pose === "point") {
    lm[4] = { x: cx - 0.05, y: cy + 0.08 };
  }

  if (pose === "pinch") {
    lm[4] = { x: cx - 0.07, y: cy - 0.01 };
    lm[8] = { x: cx - 0.07, y: cy + 0 };
  }

  return lm;
}

// Uma mão do utilizador. (mx, cy): posição espelhada no ecrã e altura.
// A etiqueta é a do MediaPipe: "Right" é a mão direita de quem usa.
function user(side, pose, mx, cy = 0.45) {
  return {
    label: side === "right" ? "Right" : "Left",
    landmarks: hand(pose, 1 - mx, cy),
  };
}

// Onde pôr a mão para o cursor cair em (sx, sy) do ecrã
function place(sx, sy) {
  const c = DEFAULT_TWO_HAND_CONFIG;
  const knuckleX = c.areaLeft + sx * (c.areaRight - c.areaLeft);
  const knuckleY = c.areaTop + sy * (c.areaBottom - c.areaTop);

  return { mx: knuckleX - 0.02, cy: knuckleY - 0.055 };
}

// Envia várias imagens e devolve as saídas
function run(rec, make, frames, t0 = 0, dt = 50) {
  const outs = [];

  for (let i = 0; i < frames; i += 1) {
    outs.push(rec.update(make(i), t0 + i * dt));
  }

  return outs;
}

const lastOf = (outs) => outs[outs.length - 1];

// ---------------------------------------------------------
// 1. Posições
// ---------------------------------------------------------

for (const pose of ["open", "fist", "pinch", "point", "other"]) {
  check(`1 reconhece '${pose}'`, classifyHand(hand(pose)).pose === pose);
}

// ---------------------------------------------------------
// 2. Qual é a esquerda e qual é a direita
// ---------------------------------------------------------

{
  const l = hand("open", 0.7);
  const r = hand("open", 0.3);

  let s = assignSides([{ label: "Right", landmarks: r }, { label: "Left", landmarks: l }]);
  check("2 etiquetas diferentes são respeitadas", s[0].side === "right" && s[1].side === "left");

  s = assignSides([{ label: "Right", landmarks: r }, { label: "Left", landmarks: l }], true);
  check("2 com a troca ligada, inverte", s[0].side === "left" && s[1].side === "right");

  s = assignSides([{ label: "Left", landmarks: hand("open", 0.7) }, { label: "Left", landmarks: hand("open", 0.3) }]);
  check("2 etiquetas iguais: decide a posição", s.find((h) => h.landmarks === s[0].landmarks).side !== undefined && s.map((h) => h.side).sort().join() === "left,right");
  const byPos = s.find((h) => h.side === "left");
  check("2 a mão mais à esquerda do ecrã é a esquerda", byPos.landmarks[0].x > 0.5);

  s = assignSides([{ label: "Right", landmarks: hand("open", 0.3) }]);
  check("2 uma só mão: confia na etiqueta", s.length === 1 && s[0].side === "right");

  s = assignSides([{ landmarks: hand("open", 0.2) }]);
  check("2 uma só mão sem etiqueta: pela posição (câmara sem espelho)", s[0].side === "right");

  check("2 sem mãos", assignSides([]).length === 0);
  check("2 ignora leituras incompletas", assignSides([{ label: "Right", landmarks: [] }]).length === 0);
  check("2 no máximo duas mãos", assignSides([{ label: "Right", landmarks: l }, { label: "Left", landmarks: r }, { label: "Left", landmarks: l }]).length === 2);
}

// ---------------------------------------------------------
// 3. Duas mãos, cada uma com o seu estado
// ---------------------------------------------------------

{
  const rec = createTwoHandRecognizer();
  const out = lastOf(run(rec, () => [user("right", "open", 0.6), user("left", "fist", 0.3)], 6));

  check("3 a direita está aberta", out.right === "open");
  check("3 a esquerda está em punho", out.left === "fist");
  check("3 o punho da esquerda não esconde o cursor da direita", out.cursor !== null);
}

{
  const rec = createTwoHandRecognizer();
  const out = lastOf(run(rec, () => [user("left", "open", 0.3)], 6));

  check("3 só a esquerda à vista: sem cursor", out.right === null && out.left === "open" && out.cursor === null);
}

// ---------------------------------------------------------
// 4. Cursor
// ---------------------------------------------------------

{
  const p = place(0.5, 0.5);
  const rec = createTwoHandRecognizer();
  const out = lastOf(run(rec, () => [user("right", "open", p.mx, p.cy)], 8));

  check("4 mão ao centro => cursor ao centro", out.cursor && near(out.cursor.x, 0.5, 0.03) && near(out.cursor.y, 0.5, 0.03));
}

{
  const a = place(0.25, 0.4);
  const b = place(0.75, 0.4);
  const rec = createTwoHandRecognizer();

  const first = lastOf(run(rec, () => [user("right", "open", a.mx, a.cy)], 8));
  const second = lastOf(run(rec, () => [user("right", "open", b.mx, b.cy)], 14, 1000));

  check("4 mão para a direita do utilizador => cursor para a direita", second.cursor.x > first.cursor.x + 0.3);
  check("4 segue a posição pedida", near(second.cursor.x, 0.75, 0.05) && near(second.cursor.y, 0.4, 0.05));
}

{
  // Suavização: com a mão parada e a tremer, o cursor treme bem menos
  const p = place(0.5, 0.5);
  const rec = createTwoHandRecognizer();
  const rawX = [];
  const cursorX = [];
  const outs = run(rec, (i) => {
    const jitter = 0.006 * Math.sin(i * 2.3) + 0.004 * Math.cos(i * 5.1);
    rawX.push(jitter);
    return [user("right", "open", p.mx + jitter, p.cy)];
  }, 80);

  for (const out of outs.slice(20)) cursorX.push(out.cursor.x);

  const std = (xs) => { const m = xs.reduce((a, b) => a + b, 0) / xs.length; return Math.sqrt(xs.reduce((a, b) => a + (b - m) ** 2, 0) / xs.length); };
  const rawStd = std(rawX.slice(20)) / (DEFAULT_TWO_HAND_CONFIG.areaRight - DEFAULT_TWO_HAND_CONFIG.areaLeft);

  check("4 o filtro tira o tremor (menos de metade)", std(cursorX) < rawStd * 0.5);
}

{
  // Punho: pausa. O cursor esconde-se e, ao voltar, não desliza do sítio antigo
  const a = place(0.2, 0.2);
  const b = place(0.8, 0.8);
  const rec = createTwoHandRecognizer();

  run(rec, () => [user("right", "open", a.mx, a.cy)], 8);

  const fist = lastOf(run(rec, () => [user("right", "fist", a.mx, a.cy)], 5, 1000));
  check("4 punho esconde o cursor", fist.cursor === null);

  const back = run(rec, () => [user("right", "open", b.mx, b.cy)], 6, 2000);
  const afterThree = back[3].cursor;
  check("4 ao voltar, o cursor aparece logo no sítio novo", afterThree && near(afterThree.x, 0.8, 0.06) && near(afterThree.y, 0.8, 0.06));
}

{
  // Mão perdida
  const p = place(0.5, 0.5);
  const rec = createTwoHandRecognizer();

  run(rec, () => [user("right", "open", p.mx, p.cy)], 8);

  const gone = run(rec, () => [], 5, 1000);
  check("4 uma falha curta da deteção mantém o cursor", gone[1].cursor !== null);
  check("4 mão perdida esconde o cursor", gone[4].cursor === null);
}

{
  // A mão esquerda não mexe no cursor
  const p = place(0.5, 0.5);
  const q = place(0.2, 0.2);
  const rec = createTwoHandRecognizer();

  run(rec, () => [user("right", "open", p.mx, p.cy), user("left", "open", 0.3)], 8);
  const out = lastOf(run(rec, () => [user("right", "open", p.mx, p.cy), user("left", "open", q.mx, q.cy)], 8, 1000));

  check("4 mexer a esquerda não mexe o cursor", near(out.cursor.x, 0.5, 0.03));
}

{
  // Com o indicador a apontar também há cursor
  const p = place(0.5, 0.5);
  const rec = createTwoHandRecognizer();
  const out = lastOf(run(rec, () => [user("right", "point", p.mx, p.cy)], 8));

  check("4 dedo a apontar também move o cursor", out.right === "point" && out.cursor !== null);
}

// ---------------------------------------------------------
// 5. Cursor parado durante a pinça
// ---------------------------------------------------------

{
  const a = place(0.5, 0.5);
  const b = place(0.7, 0.5);
  const rec = createTwoHandRecognizer();

  run(rec, () => [user("right", "open", a.mx, a.cy)], 8);

  const outs = run(rec, (i) => [user("right", "pinch", i < 2 ? a.mx : b.mx, a.cy)], 10, 1000);
  const frozen = outs.slice(2).map((o) => o.cursor.x);

  check("5 a pinça congela o cursor", frozen.every((x) => near(x, outs[1].cursor.x, 0.001)));
  check("5 e diz que está a pinçar", outs[4].cursor.pinching === true);
}

// ---------------------------------------------------------
// 6. Clique: pinça dupla
// ---------------------------------------------------------

// Sequência de poses da mão direita, uma por imagem (50 ms cada)
function sequence(rec, poses, position, side = "right", t0 = 0) {
  const outs = [];

  poses.forEach((pose, i) => {
    outs.push(rec.update([user(side, pose, position.mx, position.cy)], t0 + i * 50));
  });

  return outs;
}

const O = (n) => Array(n).fill("open");
const P = (n) => Array(n).fill("pinch");

{
  const p = place(0.4, 0.6);

  const rec = createTwoHandRecognizer();
  const outs = sequence(rec, [...O(6), ...P(4), ...O(3), ...P(4), ...O(4)], p);
  const clicks = outs.filter((o) => o.click);

  check("6 pinça dupla dá exatamente um clique", clicks.length === 1);
  check("6 o clique cai onde se apontou", near(clicks[0].cursor.x, 0.4, 0.04) && near(clicks[0].cursor.y, 0.6, 0.04));
}

{
  const p = place(0.4, 0.6);
  const rec = createTwoHandRecognizer();
  const outs = sequence(rec, [...O(6), ...P(4), ...O(8)], p);

  check("6 uma só pinça não clica", outs.every((o) => !o.click));
}

{
  const p = place(0.4, 0.6);
  const rec = createTwoHandRecognizer();
  const outs = sequence(rec, [...O(6), ...P(4), ...O(18), ...P(4), ...O(4)], p);

  check("6 duas pinças afastadas no tempo (mais de 0,7 s) não clicam", outs.every((o) => !o.click));
}

{
  const p = place(0.4, 0.6);
  const rec = createTwoHandRecognizer();
  const outs = sequence(rec, [...O(6), ...P(20), ...O(6), ...P(4), ...O(4)], p);

  check("6 uma pinça longa seguida de uma curta não clica", outs.every((o) => !o.click));
}

{
  const p = place(0.4, 0.6);
  const q = place(0.7, 0.6);
  const rec = createTwoHandRecognizer();

  const a = sequence(rec, [...O(6), ...P(4), ...O(3)], p);
  const b = sequence(rec, [...P(4), ...O(4)], q, "right", 1000);

  check("6 duas pinças em sítios diferentes não clicam", [...a, ...b].every((o) => !o.click));
}

{
  const p = place(0.4, 0.6);
  const rec = createTwoHandRecognizer();
  const outs = sequence(rec, [...O(6), ...P(4), ...O(3), ...P(4), ...O(4)], p, "left");

  check("6 a mão esquerda não clica", outs.every((o) => !o.click));
}

{
  // Um clique só por pinça dupla: uma terceira pinça logo a seguir não clica
  const p = place(0.4, 0.6);
  const rec = createTwoHandRecognizer();
  const outs = sequence(rec, [...O(6), ...P(4), ...O(3), ...P(4), ...O(3), ...P(4), ...O(4)], p);

  check("6 três pinças seguidas: só o primeiro par clica", outs.filter((o) => o.click).length === 1);
}

// ---------------------------------------------------------
// 7. Scroll: pinça mantida
// ---------------------------------------------------------

{
  const rec = createTwoHandRecognizer();
  const outs = [];

  for (let i = 0; i < 6; i += 1) outs.push(rec.update([user("right", "open", 0.5, 0.3)], i * 50));
  for (let i = 0; i < 30; i += 1) {
    const cy = i < 8 ? 0.3 : 0.3 + (i - 8) * 0.01;
    outs.push(rec.update([user("right", "pinch", 0.5, cy)], 300 + i * 50));
  }

  const total = outs.reduce((s, o) => s + o.scroll, 0);

  check("7 pinça mantida a descer dá scroll positivo", total > 0.1);
  check("7 e depois do scroll não há clique", outs.every((o) => !o.click));

  const early = outs.slice(0, 6 + 5).reduce((s, o) => s + Math.abs(o.scroll), 0);
  check("7 no início da pinça ainda não há scroll", early === 0);
}

{
  const rec = createTwoHandRecognizer();
  const outs = sequence(rec, [...O(6), ...P(4), ...O(4)], place(0.5, 0.5));

  check("7 uma pinça curta não faz scroll", outs.every((o) => o.scroll === 0));
}

// ---------------------------------------------------------
// 8. Deslize: só a mão dos comandos (a esquerda)
// ---------------------------------------------------------

function swipeRun(side, from, to) {
  const rec = createTwoHandRecognizer();

  run(rec, () => [user(side, "open", from)], 6);

  const outs = run(rec, (i) => [user(side, "open", from + ((to - from) * (i + 1)) / 7)], 7, 400);

  return outs.map((o) => o.swipe).filter(Boolean);
}

check("8 a esquerda desliza para a esquerda", swipeRun("left", 0.7, 0.4).join() === "left");
check("8 a esquerda desliza para a direita", swipeRun("left", 0.3, 0.6).join() === "right");
check("8 a mão do cursor não faz deslizes (mexe o cursor)", swipeRun("right", 0.7, 0.4).length === 0);

{
  const rec = createTwoHandRecognizer({ cursorHand: "left" });

  run(rec, () => [user("right", "open", 0.7)], 6);
  const outs = run(rec, (i) => [user("right", "open", 0.7 - (0.3 * (i + 1)) / 7)], 7, 400);

  check("8 canhotos: com o cursor na esquerda, a direita desliza", outs.some((o) => o.swipe === "left"));
}

// ---------------------------------------------------------
// 9. Palmas abertas a afastar: nova conversa
// ---------------------------------------------------------

function spreadRun({ l0, r0, l1, r1, frames = 9, dt = 50, labels = ["Left", "Right"] }) {
  const rec = createTwoHandRecognizer();
  const mk = (lx, rx) => [
    { label: labels[0], landmarks: hand("open", 1 - lx, 0.45) },
    { label: labels[1], landmarks: hand("open", 1 - rx, 0.45) },
  ];

  run(rec, () => mk(l0, r0), 6);

  const outs = run(rec, (i) => mk(l0 + ((l1 - l0) * (i + 1)) / frames, r0 + ((r1 - r0) * (i + 1)) / frames), frames, 400, dt);

  return { rec, outs };
}

{
  const { outs } = spreadRun({ l0: 0.4, r0: 0.6, l1: 0.25, r1: 0.75 });
  check("9 palmas abertas a afastar abrem uma nova conversa", outs.filter((o) => o.newChat).length === 1);
  check("9 e não deslizam nem clicam ao mesmo tempo", outs.every((o) => !o.swipe && !o.click));
}

{
  const { outs } = spreadRun({ l0: 0.4, r0: 0.6, l1: 0.5, r1: 0.7 });
  check("9 as duas mãos a andar para o mesmo lado não contam", outs.every((o) => !o.newChat));
}

{
  const { outs } = spreadRun({ l0: 0.4, r0: 0.6, l1: 0.25, r1: 0.75, frames: 30, dt: 100 });
  check("9 afastar devagar (3 s) não conta", outs.every((o) => !o.newChat));
}

{
  const { outs } = spreadRun({ l0: 0.4, r0: 0.6, l1: 0.35, r1: 0.65 });
  check("9 afastar pouco não conta", outs.every((o) => !o.newChat));
}

{
  const { outs } = spreadRun({ l0: 0.4, r0: 0.6, l1: 0.25, r1: 0.75, labels: ["Left", "Left"] });
  check("9 funciona mesmo com as etiquetas esquerda/direita trocadas", outs.filter((o) => o.newChat).length === 1);
}

{
  const { outs } = spreadRun({ l0: 0.25, r0: 0.75, l1: 0.4, r1: 0.6 });
  check("9 juntar as mãos não abre nova conversa", outs.every((o) => !o.newChat));
}

{
  // Só há uma abertura por gesto (pausa entre aberturas)
  const { rec, outs } = spreadRun({ l0: 0.4, r0: 0.6, l1: 0.25, r1: 0.75 });
  const mk = (lx, rx) => [user("left", "open", lx), user("right", "open", rx)];
  const again = run(rec, (i) => mk(0.4 - 0.0, 0.6 + 0.0), 4, 1000);
  const more = run(rec, (i) => mk(0.4 - (0.15 * (i + 1)) / 9, 0.6 + (0.15 * (i + 1)) / 9), 9, 1200);

  check("9 uma segunda abertura logo a seguir é ignorada", more.every((o) => !o.newChat));
}

// ---------------------------------------------------------
// 10. Zoom: as duas mãos em pinça
// ---------------------------------------------------------

function zoomRun(d0, d1, frames = 8) {
  const rec = createTwoHandRecognizer();
  const center = 0.5;
  const mk = (d) => [user("left", "pinch", center - d / 2), user("right", "pinch", center + d / 2)];

  const hold = run(rec, () => mk(d0), 6);
  const outs = run(rec, (i) => mk(d0 + ((d1 - d0) * (i + 1)) / frames), frames, 400);

  return { rec, hold, outs, mk };
}

{
  const { hold, outs } = zoomRun(0.3, 0.6);
  const last = lastOf(outs);

  check("10 as duas pinças ativam o zoom", lastOf(hold).zoom.active === true);
  check("10 afastar para o dobro dá factor ~2", last.zoom.active && near(last.zoom.factor, 2, 0.1));
  check("10 durante o zoom o cursor esconde-se", last.cursor === null);
  check("10 e não há cliques nem scroll", outs.every((o) => !o.click && o.scroll === 0));
}

{
  const { outs } = zoomRun(0.5, 0.25);
  check("10 juntar as mãos dá factor ~0,5", near(lastOf(outs).zoom.factor, 0.5, 0.05));
}

{
  const { rec, outs, mk } = zoomRun(0.3, 0.6);
  const end = rec.update([user("left", "open", 0.35), user("right", "open", 0.65)], 2000);
  const end2 = rec.update([user("left", "open", 0.35), user("right", "open", 0.65)], 2050);

  check("10 ao largar, o zoom termina (uma vez)", end.zoom.ended === true && end.zoom.active === false && end2.zoom.ended === false);
  check("10 o factor final é o último", near(end.zoom.factor, 2, 0.1));
}

{
  // Depois de um zoom, nada de cliques nem deslizes durante um bocado
  const { rec } = zoomRun(0.3, 0.6);
  const p = place(0.4, 0.6);
  const outs = [];
  const poses = [...O(3), ...P(4), ...O(3), ...P(4), ...O(4)];

  poses.forEach((pose, i) => {
    outs.push(rec.update([user("right", pose, p.mx, p.cy)], 2000 + i * 50));
  });

  check("10 logo a seguir ao zoom não há cliques acidentais", outs.every((o) => !o.click));
}

{
  const { outs } = zoomRun(0.04, 0.07);
  check("10 mãos coladas (menos de 0,08) não iniciam o zoom", outs.every((o) => !o.zoom.active));
}

// ---------------------------------------------------------
// 11. Repor o zoom: os dois punhos mantidos
// ---------------------------------------------------------

{
  const rec = createTwoHandRecognizer();
  const mk = () => [user("left", "fist", 0.35), user("right", "fist", 0.65)];
  const outs = run(rec, mk, 45);

  check("11 dois punhos mantidos repõem o zoom (uma vez)", outs.filter((o) => o.resetZoom).length === 1);

  const early = outs.slice(0, 15).some((o) => o.resetZoom);
  check("11 não repõe logo à primeira", early === false);
}

{
  const rec = createTwoHandRecognizer();
  const outs = run(rec, () => [user("left", "fist", 0.35), user("right", "open", 0.65)], 45);

  check("11 um punho só não repõe", outs.every((o) => !o.resetZoom));
}

// ---------------------------------------------------------
// 12. A etiqueta oscila com uma só mão à vista
// ---------------------------------------------------------

{
  const p = place(0.5, 0.5);
  const rec = createTwoHandRecognizer();
  const labels = ["Right", "Right", "Right", "Right", "Right", "Left", "Left", "Right", "Right"];
  const outs = labels.map((label, i) => rec.update([{ label, landmarks: hand("open", 1 - p.mx, p.cy) }], i * 50));

  check("12 a etiqueta a oscilar não troca a mão", outs.slice(5).every((o) => o.right !== null && o.left === null));
  check("12 e o cursor continua", outs.slice(5).every((o) => o.cursor !== null));
}

// ---------------------------------------------------------
// 13. Filtro One Euro
// ---------------------------------------------------------

{
  const f = createOneEuro(1, 12, 1);
  check("13 a primeira leitura passa tal e qual", f.filter(0.4, 0) === 0.4);

  let v = 0;
  for (let i = 1; i <= 15; i += 1) v = f.filter(0.9, i * 50);
  check("13 acompanha um salto grande em poucas imagens", near(v, 0.9, 0.05));

  f.reset();
  check("13 reset", f.filter(0.2, 5000) === 0.2);
}

// ---------------------------------------------------------
// 14. Casos estranhos
// ---------------------------------------------------------

{
  const rec = createTwoHandRecognizer();
  const flat = Array.from({ length: 21 }, () => ({ x: 0.5, y: 0.5 }));
  const outs = run(rec, () => [{ label: "Right", landmarks: flat }], 8);

  check("14 mão com todos os pontos iguais não rebenta", outs.length === 8);
}

{
  const rec = createTwoHandRecognizer();
  const out = rec.update([], 0);

  check("14 sem mãos desde o início", out.left === null && out.right === null && out.cursor === null && !out.click && !out.newChat);
}

console.log(failures === 0 ? "\nTodos os testes passaram." : `\n${failures} teste(s) falharam.`);

process.exit(failures === 0 ? 0 : 1);