// JARVIS como aplicação do Windows: orbe no ecrã, janela e ícone junto ao
// relógio. A interface e o backend são os mesmos da versão no browser.
const {
  app, BrowserWindow, Menu, Tray, desktopCapturer, dialog, globalShortcut,
  ipcMain, nativeImage, screen, session, shell,
} = require("electron");
const { spawn, spawnSync } = require("node:child_process");
const fs = require("node:fs");
const http = require("node:http");
const path = require("node:path");

const ROOT = path.join(__dirname, "..");
const UI = "http://localhost:5173";
const HEALTH = "http://127.0.0.1:8000/api/health";
const ICON = path.join(__dirname, "icon.png");
const ORB = 76;
const SHORTCUT = "Control+Alt+J";

let win = null;
let orb = null;
let tray = null;
let compact = true;
let quitting = false;
let fullBounds = null;
const children = new Map();

app.setAppUserModelId("JARVIS");
// O JARVIS pode falar sem teres clicado primeiro na janela
app.commandLine.appendSwitch("autoplay-policy", "no-user-gesture-required");

// ---------------------------------------------------------
// Backend e frontend
// ---------------------------------------------------------

const isUp = (url) =>
  new Promise((resolve) => {
    const request = http.get(url, (response) => {
      response.resume();
      resolve(response.statusCode === 200);
    });
    request.on("error", () => resolve(false));
    request.setTimeout(5000, () => request.destroy());
  });

const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
const logFile = (name) => path.join(app.getPath("userData"), `${name}.log`);

// Acrescenta ao registo; acima de 1 MB guarda o antigo em ".old"
function openLog(name) {
  const file = logFile(name);

  try {
    if (fs.statSync(file).size > 1_000_000) fs.renameSync(file, `${file}.old`);
  } catch {
    // Ainda não existe
  }

  return file;
}

function log(message) {
  console.log(message);
  fs.appendFileSync(openLog("launcher"),
    `${new Date().toISOString()} ${message}\n`);
}

function python() {
  const exe = process.platform === "win32" ? "Scripts/python.exe" : "bin/python";
  const found = [".venv", "backend/.venv", "venv", "backend/venv"]
    .map((folder) => path.join(ROOT, folder, exe))
    .find((file) => fs.existsSync(file));

  return found ?? "python";
}

function ollama() {
  const installed = path.join(
    process.env.LOCALAPPDATA ?? "", "Programs/Ollama/ollama.exe");

  return process.platform === "win32" && fs.existsSync(installed)
    ? installed
    : "ollama";
}

function ollamaUrl() {
  const host = (process.env.OLLAMA_HOST || "127.0.0.1:11434")
    .replace(/^https?:\/\//, "")
    .replace("0.0.0.0", "127.0.0.1")
    .replace(/\/$/, "");

  return `http://${host.includes(":") ? host : `${host}:11434`}/api/version`;
}

// Pela ordem em que arrancam. "required": sem ele o chat não abre
const SERVICES = [
  { name: "ollama", label: "Ollama", url: ollamaUrl(), required: false,
    command: ollama, args: ["serve"], folder: "." },
  { name: "backend", label: "Backend (FastAPI)", url: HEALTH, required: true,
    command: python, folder: "backend",
    args: ["-m", "uvicorn", "app.main:app", "--port", "8000"] },
  { name: "frontend", label: "Interface", url: UI, required: true,
    command: () => "node", folder: "frontend",
    args: ["node_modules/vite/bin/vite.js", "--port", "5173", "--strictPort"] },
];

function start(service) {
  const output = fs.openSync(openLog(service.name), "a");
  const child = spawn(service.command(), service.args, {
    cwd: path.join(ROOT, service.folder),
    env: { ...process.env, PYTHONUTF8: "1", PYTHONUNBUFFERED: "1" },
    stdio: ["ignore", output, output],
    windowsHide: true,
  });
  fs.closeSync(output);
  child.on("error", (error) => {
    child.failed = true;
    log(`${service.label}: não arrancou (${error.message})`);
  });
  child.on("exit", (code) => !quitting && log(`${service.label}: terminou (${code})`));
  children.set(service.name, child);
  log(`${service.label}: a arrancar`);
}

// Só termina o que esta aplicação arrancou
function stop(name) {
  const child = children.get(name);
  children.delete(name);
  if (!child?.pid || child.exitCode !== null) return;

  // No Windows, o python da .venv e o Ollama criam mais processos
  if (process.platform === "win32") {
    spawnSync("taskkill", ["/pid", String(child.pid), "/T", "/F"],
      { windowsHide: true });
  } else {
    child.kill();
  }
}

const stopServices = () => [...children.keys()].forEach(stop);

// Arranca o que faltar e devolve os serviços que não responderam
async function ensureServices() {
  const results = await Promise.all(SERVICES.map(async (service) => {
    if (await isUp(service.url)) return null;

    stop(service.name); // um processo nosso que tenha deixado de responder
    start(service);
    const child = children.get(service.name);

    for (let attempt = 0; attempt < 60 && !quitting; attempt++) {
      await sleep(1000);
      if (await isUp(service.url)) return null;
      if (child.failed || child.exitCode !== null) break;
    }

    log(`${service.label}: não responde`);
    return service;
  }));

  return results.filter(Boolean);
}

// ---------------------------------------------------------
// Arranque e recuperação
// ---------------------------------------------------------

let busy = false;
let opened = false;
const misses = new Map();

function showStatus(state) {
  return win.loadFile(path.join(__dirname, "status.html"),
    { query: { state: JSON.stringify(state) } });
}

async function openChat() {
  try {
    await win.loadURL(UI);
    opened = true;
  } catch (error) {
    log(`Não consegui abrir a interface (${error.message})`);
    await showStatus({ failed: ["Interface"], canOpen: false });
    showWindow();
  }
}

async function boot() {
  if (busy) return;
  busy = true;

  try {
    await showStatus({ failed: [] });
    const failed = await ensureServices();

    if (quitting) return;

    if (!failed.length) {
      await openChat();
    } else {
      await showStatus({
        failed: failed.map((service) => service.label),
        canOpen: !failed.some((service) => service.required),
      });
      showWindow();
    }
  } finally {
    busy = false;
  }
}

// Depois de aberto, avisa se um serviço deixar de responder. A interface
// não é recarregada, para não se perder o que está no ecrã.
async function watch() {
  if (!opened || busy || quitting) return;
  busy = true;

  try {
    const lost = [];

    for (const service of SERVICES) {
      const count = (await isUp(service.url))
        ? 0
        : (misses.get(service.name) ?? 0) + 1;
      misses.set(service.name, count);
      // Três falhas seguidas, para não avisar por uma demora. Só avisa uma vez
      if (count === 3) lost.push(service.label);
    }

    if (!lost.length || quitting) return;

    log(`Deixou de responder: ${lost.join(", ")}`);
    let pending = lost;

    while (pending.length && !quitting) {
      const { response } = await dialog.showMessageBox({
        type: "error",
        title: "JARVIS",
        message: `Deixou de responder: ${pending.join(", ")}`,
        detail: `Os registos estão em ${app.getPath("userData")}`,
        buttons: ["Tentar novamente", "Ignorar"],
        cancelId: 1,
      });

      if (response !== 0) break;
      pending = (await ensureServices()).map((service) => service.label);
      if (!pending.length) misses.clear();
    }
  } finally {
    busy = false;
  }
}

// ---------------------------------------------------------
// Janelas
// ---------------------------------------------------------

const preload = path.join(__dirname, "preload.js");
const positionFile = () => path.join(app.getPath("userData"), "orb.json");
const hiddenFile = () => path.join(app.getPath("userData"), "orb-hidden");

let orbEnabled = true;

// A orbe só aparece se estiver ligada e o JARVIS não estiver à vista
function syncOrb() {
  if (!orb || orb.isDestroyed()) return;
  const open = win.isVisible() && !win.isMinimized();

  if (orbEnabled && !open) orb.showInactive();
  else orb.hide();
}

function setOrbEnabled(value) {
  orbEnabled = value;
  if (value) fs.rmSync(hiddenFile(), { force: true });
  else fs.writeFileSync(hiddenFile(), "");
  syncOrb();
}

function orbPosition() {
  const area = screen.getPrimaryDisplay().workArea;

  try {
    const saved = JSON.parse(fs.readFileSync(positionFile(), "utf8"));
    // Ignora posições num monitor que já não está ligado
    const visible = screen.getAllDisplays().some(({ workArea: a }) =>
      saved.x >= a.x && saved.x < a.x + a.width &&
      saved.y >= a.y && saved.y < a.y + a.height);
    if (visible) return saved;
  } catch {
    // Primeira vez
  }

  return { x: area.x + area.width - ORB - 24, y: area.y + area.height - ORB - 24 };
}

function createOrb() {
  orb = new BrowserWindow({
    ...orbPosition(),
    width: ORB, height: ORB, frame: false, transparent: true,
    resizable: false, maximizable: false, fullscreenable: false,
    skipTaskbar: true, focusable: false, hasShadow: false, show: false,
    webPreferences: { preload },
  });
  orb.once("ready-to-show", syncOrb);
  orb.setAlwaysOnTop(true, "screen-saver");
  orb.loadFile(path.join(__dirname, "orb.html"));
}

function createWindow() {
  win = new BrowserWindow({
    width: 440, height: 680, show: false, title: "JARVIS", icon: ICON,
    backgroundColor: "#050b16", autoHideMenuBar: true,
    // Continua a responder, falar e avisar mesmo escondida
    webPreferences: { preload, backgroundThrottling: false },
  });
  win.removeMenu();
  win.on("page-title-updated", (event) => event.preventDefault());

  for (const change of ["show", "hide", "minimize", "restore"]) {
    win.on(change, syncOrb);
  }

  // Fechar só esconde: a resposta em curso não é interrompida
  win.on("close", (event) => {
    if (quitting) return;
    event.preventDefault();
    win.hide();
  });

  // Ligações externas abrem no browser normal
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:/.test(url)) void shell.openExternal(url);
    return { action: "deny" };
  });
  win.webContents.on("will-navigate", (event, url) => {
    if (url.startsWith(UI)) return;
    event.preventDefault();
    if (/^https?:/.test(url)) void shell.openExternal(url);
  });
}

// Painel compacto junto à orbe, ou a interface completa
function applyMode(next) {
  if (next === compact) return;
  compact = next;

  if (compact) {
    fullBounds = win.getNormalBounds();
    win.setFullScreen(false);
    win.unmaximize();
    placePanel();
  } else {
    win.setAlwaysOnTop(false);
    if (fullBounds) win.setBounds(fullBounds);
    else {
      win.setSize(1280, 820);
      win.center();
    }
  }
}

function placePanel() {
  const at = orb.getBounds();
  const area = screen.getDisplayMatching(at).workArea;
  const width = Math.min(440, area.width);
  const height = Math.min(680, area.height);
  const clamp = (value, min, max) => Math.max(min, Math.min(value, max));
  const above = at.y - height - 8;

  win.setBounds({
    x: clamp(at.x + at.width - width, area.x, area.x + area.width - width),
    y: clamp(above >= area.y ? above : at.y + at.height + 8,
      area.y, area.y + area.height - height),
    width, height,
  });
  win.setAlwaysOnTop(true, "floating");
}

function showWindow() {
  if (compact) placePanel();
  if (win.isMinimized()) win.restore();
  win.show();
  win.focus();
}

const toggleWindow = () =>
  win.isVisible() && !win.isMinimized() ? win.hide() : showWindow();

// ---------------------------------------------------------
// Permissões, ícone e mensagens da interface
// ---------------------------------------------------------

function setPermissions() {
  const allowed = ["media", "notifications", "fullscreen",
    "clipboard-sanitized-write", "display-capture"];
  const ours = (url) => String(url).startsWith(UI);

  session.defaultSession.setPermissionRequestHandler(
    (contents, permission, done) =>
      done(ours(contents.getURL()) && allowed.includes(permission)));
  session.defaultSession.setPermissionCheckHandler(
    (_contents, permission, origin) =>
      ours(origin) && allowed.includes(permission));

  // Partilha do ecrã: és tu que escolhes o que partilhar
  session.defaultSession.setDisplayMediaRequestHandler(async (_request, done) => {
    const sources = (await desktopCapturer.getSources({
      types: ["screen", "window"], thumbnailSize: { width: 0, height: 0 },
    })).slice(0, 10);
    const { response } = await dialog.showMessageBox(win, {
      message: "O que queres partilhar com o JARVIS?",
      buttons: [...sources.map((source) => source.name), "Cancelar"],
      cancelId: sources.length,
      noLink: true,
    });

    try {
      done(sources[response] ? { video: sources[response] } : {});
    } catch {
      // Cancelado: o Electron lança um erro que não interessa
    }
  });
}

function createTray() {
  tray = new Tray(nativeImage.createFromPath(ICON).resize({ width: 16 }));
  tray.setToolTip("JARVIS");
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: "Abrir o JARVIS", click: showWindow },
    { label: "Ligar ou desligar a orbe",
      click: () => setOrbEnabled(!orbEnabled) },
    { label: "Abrir a pasta dos registos",
      click: () => shell.openPath(app.getPath("userData")) },
    { type: "separator" },
    { label: "Sair", click: () => app.quit() },
  ]));
  tray.on("click", toggleWindow);
}

function listen() {
  let drag = null;
  const fromOrb = (event) => event.sender === orb.webContents;
  const fromUi = (event) => event.sender === win.webContents;

  ipcMain.on("orb:down", (event) => {
    if (!fromOrb(event)) return;
    drag = { mouse: screen.getCursorScreenPoint(), at: orb.getPosition(), moved: false };
  });
  ipcMain.on("orb:move", (event) => {
    if (!fromOrb(event) || !drag) return;
    const mouse = screen.getCursorScreenPoint();
    const dx = mouse.x - drag.mouse.x;
    const dy = mouse.y - drag.mouse.y;
    if (!drag.moved && Math.hypot(dx, dy) < 5) return;
    drag.moved = true;
    // setBounds mantém o tamanho em ecrãs com escala diferente de 100%
    orb.setBounds({ x: drag.at[0] + dx, y: drag.at[1] + dy, width: ORB, height: ORB });
  });
  ipcMain.on("orb:up", (event) => {
    if (!fromOrb(event) || !drag) return;
    if (drag.moved) {
      const [x, y] = orb.getPosition();
      fs.writeFileSync(positionFile(), JSON.stringify({ x, y }));
    } else {
      toggleWindow();
    }
    drag = null;
  });

  ipcMain.on("orb:menu", (event) => {
    if (!fromOrb(event)) return;
    Menu.buildFromTemplate([
      { label: "Abrir o JARVIS", click: showWindow },
      { label: "Tirar a orbe do ecrã", click: () => setOrbEnabled(false) },
    ]).popup({ window: orb });
  });
  ipcMain.handle("ui:orb", (event, value) => {
    if (!fromUi(event)) return true;
    if (typeof value === "boolean") setOrbEnabled(value);
    return orbEnabled;
  });

  ipcMain.on("status:retry", (event) => fromUi(event) && void boot());
  ipcMain.on("status:open", (event) => fromUi(event) && void openChat());
  ipcMain.on("status:logs", (event) =>
    fromUi(event) && shell.openPath(app.getPath("userData")));

  ipcMain.on("ui:compact", (event, value) => fromUi(event) && applyMode(Boolean(value)));
  ipcMain.on("ui:hide", (event) => fromUi(event) && win.hide());
  ipcMain.on("ui:state", (event, state) =>
    fromUi(event) && orb.webContents.send("orb:state", String(state)));
}

// ---------------------------------------------------------
// Arranque
// ---------------------------------------------------------

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", () => win && showWindow());
  app.on("before-quit", () => (quitting = true));
  app.on("will-quit", () => {
    globalShortcut.unregisterAll();
    stopServices();
  });

  app.whenReady().then(async () => {
    orbEnabled = !fs.existsSync(hiddenFile());
    setPermissions();
    createWindow();
    createOrb();
    createTray();
    listen();

    if (!globalShortcut.register(SHORTCUT, toggleWindow)) {
      console.warn(`Atalho ${SHORTCUT} já em uso`);
    }

    process.on("uncaughtException", (error) => log(`Erro: ${error.stack}`));
    process.on("unhandledRejection", (error) => log(`Erro: ${error}`));
    log("JARVIS a iniciar");

    setInterval(() => void watch(), 10_000);
    await boot();
  });
}
