// Testes da lógica dos gestos, com mãos "desenhadas" à mão (sem câmara).
//
//   node scripts/test-gestures.mjs
//
// Precisa de Node 22.18 ou mais recente (lê TypeScript diretamente).

import { createRecognizer } from "../src/gestures/recognizer.ts";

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
// (cx, cy) é o centro aproximado; as coordenadas são as da câmara
// (sem espelho; y a crescer para baixo).
// ---------------------------------------------------------

function hand(pose, cx = 0.5, cy = 0.5) {
  const lm = Array.from({ length: 21 }, () => ({ x: cx, y: cy }));

  lm[0] = { x: cx, y: cy + 0.2 };

  const mcpX = [cx - 0.04, cx, cx + 0.04, cx + 0.08];
  const mcpY = [cy + 0.06, cy + 0.05, cy + 0.06, cy + 0.08];

  // pose por dedo: "up" estendido | "curl" dobrado
  const fingers = {
    open: ["up", "up", "up", "up"],
    fist: ["curl", "curl", "curl", "curl"],
    pinch: ["curl", "up", "up", "up"],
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

  // polegar
  lm[1] = { x: cx - 0.05, y: cy + 0.15 };
  lm[2] = { x: cx - 0.09, y: cy + 0.1 };
  lm[3] = { x: cx - 0.12, y: cy + 0.06 };
  lm[4] = { x: cx - 0.14, y: cy + 0.02 };

  if (pose === "fist") {
    lm[4] = { x: cx - 0.05, y: cy + 0.08 };
  }

  if (pose === "pinch") {
    // ponta do indicador encostada à ponta do polegar
    lm[4] = { x: cx - 0.07, y: cy - 0.01 };
    lm[8] = { x: cx - 0.07, y: cy + 0 };
  }

  return lm;
}

// Envia várias imagens iguais e devolve a última saída
function feed(rec, lm, frames, startT = 0, stepMs = 50) {
  let out;

  for (let i = 0; i < frames; i += 1) {
    out = rec.update(lm, startT + i * stepMs);
  }

  return out;
}

// ---------------------------------------------------------
// 1. Posições
// ---------------------------------------------------------

for (const pose of ["open", "fist", "pinch", "other"]) {
  const rec = createRecognizer();
  const out = feed(rec, hand(pose), 4);

  check(`1 reconhece '${pose}'`, out.pose === pose && out.present);
}

{
  const rec = createRecognizer();
  const out = rec.update(hand("open"), 0);

  check("1 uma só imagem ainda não conta (pose = none)", out.pose === "none" && out.present);
}

// ---------------------------------------------------------
// 2. Estabilidade
// ---------------------------------------------------------

{
  const rec = createRecognizer();

  feed(rec, hand("open"), 4);

  let out = rec.update(hand("fist"), 300);
  check("2 uma imagem de ruído não muda a posição", out.pose === "open");

  out = rec.update(hand("open"), 350);
  check("2 e volta ao normal", out.pose === "open");

  feed(rec, hand("fist"), 3, 400);
  out = rec.update(hand("fist"), 550);
  check("2 três imagens seguidas mudam a posição", out.pose === "fist");
}

// ---------------------------------------------------------
// 3. Mira
// ---------------------------------------------------------

{
  const rec = createRecognizer();

  // O centro da palma desta mão sintética fica cerca de 0,09 abaixo de cy,
  // por isso cy = 0,41 põe a palma a meio da imagem.
  const out = feed(rec, hand("open", 0.5, 0.41), 8);

  check("3 mão ao centro aponta ao centro", out.aim !== null && near(out.aim.x, 0.5, 0.12) && near(out.aim.y, 0.5, 0.12));
}

{
  // Mão para a direita de quem a usa = x da câmara a diminuir (a câmara não é espelhada)
  const rec = createRecognizer();
  const left = feed(rec, hand("open", 0.7, 0.5), 8);
  const rec2 = createRecognizer();
  const right = feed(rec2, hand("open", 0.3, 0.5), 8);

  check("3 mão à direita do utilizador => mira à direita", right.aim.x > left.aim.x + 0.4);
}

{
  const rec = createRecognizer();
  const out = feed(rec, hand("fist", 0.5, 0.5), 5);

  check("3 punho não aponta", out.aim === null);
}

// ---------------------------------------------------------
// 4. Deslize
// ---------------------------------------------------------

// Mexe a mão (palma aberta) de fromX para toX (coordenadas da câmara),
// em "frames" imagens, depois de a posição estar estável.
function swipeRun(rec, fromX, toX, frames, stepMs, startT = 0, pose = "open") {
  feed(rec, hand(pose, fromX), 4, startT);

  const outputs = [];

  for (let i = 1; i <= frames; i += 1) {
    const x = fromX + ((toX - fromX) * i) / frames;

    outputs.push(rec.update(hand(pose, x), startT + 200 + i * stepMs));
  }

  return outputs.map((o) => o.swipe).filter(Boolean);
}

{
  // Câmara sem espelho: x a diminuir = mão a ir para a direita do utilizador
  const swipes = swipeRun(createRecognizer(), 0.65, 0.35, 7, 50);

  check("4 deslize para a direita do utilizador", swipes.length === 1 && swipes[0] === "right");
}

{
  const swipes = swipeRun(createRecognizer(), 0.35, 0.65, 7, 50);

  check("4 deslize para a esquerda do utilizador", swipes.length === 1 && swipes[0] === "left");
}

{
  const swipes = swipeRun(createRecognizer(), 0.65, 0.35, 15, 100);

  check("4 movimento lento (1,5 s) não é deslize", swipes.length === 0);
}

{
  const swipes = swipeRun(createRecognizer(), 0.55, 0.45, 5, 50);

  check("4 movimento curto não é deslize", swipes.length === 0);
}

{
  const swipes = swipeRun(createRecognizer(), 0.65, 0.35, 7, 50, 0, "fist");

  check("4 com o punho fechado não há deslize (pausa)", swipes.length === 0);
}

{
  // Movimento diagonal: muito vertical
  const rec = createRecognizer();

  feed(rec, hand("open", 0.6, 0.3), 4);

  let found = null;

  for (let i = 1; i <= 7; i += 1) {
    const out = rec.update(hand("open", 0.6 - 0.03 * i, 0.3 + 0.07 * i), 200 + i * 50);

    found = found || out.swipe;
  }

  check("4 movimento sobretudo vertical não é deslize", found === null);
}

{
  // Segundo deslize dentro de 1 s é ignorado; depois da pausa já conta
  const rec = createRecognizer();

  const first = swipeRun(rec, 0.65, 0.35, 7, 50, 0);

  const outputs = [];

  for (let i = 1; i <= 7; i += 1) {
    outputs.push(rec.update(hand("open", 0.35 + (0.3 * i) / 7), 600 + i * 50));
  }

  const second = outputs.map((o) => o.swipe).filter(Boolean);

  check("4 primeiro deslize reconhecido", first.length === 1);
  check("4 deslize logo a seguir (retorno da mão) é ignorado", second.length === 0);

  const later = [];

  feed(rec, hand("open", 0.65), 3, 1600);

  for (let i = 1; i <= 7; i += 1) {
    later.push(rec.update(hand("open", 0.65 - (0.3 * i) / 7), 1800 + i * 50));
  }

  check("4 passada a pausa, novo deslize conta", later.map((o) => o.swipe).filter(Boolean).length === 1);
}

// ---------------------------------------------------------
// 5. Scroll com a pinça
// ---------------------------------------------------------

{
  const rec = createRecognizer();

  feed(rec, hand("pinch", 0.5, 0.3), 5);

  let total = 0;

  for (let i = 1; i <= 5; i += 1) {
    total += rec.update(hand("pinch", 0.5, 0.3 + 0.02 * i), 400 + i * 50).scroll;
  }

  check("5 pinça a descer dá scroll positivo (~0,10)", near(total, 0.1, 0.02));
}

{
  const rec = createRecognizer();

  feed(rec, hand("pinch", 0.5, 0.6), 5);

  let total = 0;

  for (let i = 1; i <= 5; i += 1) {
    total += rec.update(hand("pinch", 0.5, 0.6 - 0.02 * i), 400 + i * 50).scroll;
  }

  check("5 pinça a subir dá scroll negativo", near(total, -0.1, 0.02));
}

{
  const rec = createRecognizer();

  feed(rec, hand("open", 0.5, 0.3), 5);

  let total = 0;

  for (let i = 1; i <= 5; i += 1) {
    total += Math.abs(rec.update(hand("open", 0.5, 0.3 + 0.02 * i), 400 + i * 50).scroll);
  }

  check("5 palma aberta não faz scroll", total === 0);
}

{
  const rec = createRecognizer();

  feed(rec, hand("pinch", 0.5, 0.4), 5);

  let total = 0;

  for (let i = 1; i <= 10; i += 1) {
    total += Math.abs(rec.update(hand("pinch", 0.5, 0.4 + 0.0005 * (i % 2)), 400 + i * 50).scroll);
  }

  check("5 tremor pequeno é ignorado", total === 0);
}

// ---------------------------------------------------------
// 6. Mão perdida
// ---------------------------------------------------------

{
  const rec = createRecognizer();

  feed(rec, hand("open"), 5);

  let out = rec.update(null, 300);
  check("6 uma falha da deteção não faz perder a mão", out.present && out.pose === "open");

  out = rec.update(null, 350);
  out = rec.update(null, 400);
  check("6 três falhas seguidas ainda aguentam", out.present);

  out = rec.update(null, 450);
  check("6 à quarta falha a mão dá-se por perdida", !out.present && out.pose === "none" && out.aim === null);

  out = rec.update(hand("open"), 500);
  check("6 quando volta, tem de estabilizar de novo", out.present && out.pose === "none");

  out = feed(rec, hand("open"), 3, 550);
  check("6 e depois reconhece", out.pose === "open");
}

{
  const rec = createRecognizer();
  const out = rec.update(null, 0);

  check("6 sem mão desde o início", !out.present && out.pose === "none");
}

// ---------------------------------------------------------
// 7. Casos estranhos
// ---------------------------------------------------------

{
  const rec = createRecognizer();
  const flat = Array.from({ length: 21 }, () => ({ x: 0.5, y: 0.5 }));
  const out = feed(rec, flat, 5);

  check("7 mão com todos os pontos iguais não rebenta", out.present);
}

{
  const rec = createRecognizer();
  const out = rec.update(hand("open").slice(0, 10), 0);

  check("7 menos de 21 pontos conta como sem mão", !out.present);
}

console.log(failures === 0 ? "\nTodos os testes passaram." : `\n${failures} teste(s) falharam.`);

process.exit(failures === 0 ? 0 : 1);