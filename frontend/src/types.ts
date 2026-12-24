export type Sender = "user" | "jarvis";

export type StepStatus = "running" | "done" | "error";

// Um passo do JARVIS (normalmente o uso de uma ferramenta)
export type Step = {
  id: string;
  name: string;
  runningLabel: string;
  doneLabel: string;
  detail?: string;
  status: StepStatus;
  // O que a ferramenta devolveu e quanto demorou
  result?: string;
  startedAt?: number;
  durationMs?: number;
  // Notas do Obsidian que este passo entregou ao modelo
  notes?: string[];
  // Argumentos com que a ferramenta foi chamada
  args?: Record<string, unknown>;
};

export type Message = {
  id: string;
  sender: Sender;
  text: string;
  time: number;
  isError?: boolean;
  // A resposta ainda está a ser produzida
  pending?: boolean;
  // Parada pelo utilizador
  stopped?: boolean;
  // Quanto tempo demorou a resposta
  durationMs?: number;
  steps?: Step[];
  // Respostas propostas quando o JARVIS pede autorização
  choices?: Choice[];
};

export type Choice = { label: string; reply: string };

export type BackendStatus = "checking" | "online" | "offline";

// Estado do modelo de IA (Ollama)
export type LlmState = "checking" | "online" | "offline" | "model_missing";

export type LlmStatus = {
  state: LlmState;
  model: string | null;
  // Modelo usado para ver o ecrã
  visionModel?: string;
};

// O que está a impedir o JARVIS de responder (se alguma coisa)
export type Issue = "none" | "backend" | "ollama" | "model";

export type OrbState =
  | "idle"
  | "listening"
  | "thinking"
  | "working"
  | "responding"
  | "speaking"
  | "offline";

// Vista principal da aplicação
export type View = "chat" | "memory" | "history" | "knowledge" | "activity" | "tasks" | "settings";

// Uma ação registada (GET /api/actions)
export type ActionRecord = {
  id: number;
  name: string;
  arguments: Record<string, unknown>;
  model: string | null;
  status: "running" | "done" | "error" | "interrupted";
  result: string | null;
  // Segundos (como no backend)
  started_at: number;
  finished_at: number | null;
};

export type TaskStatus =
  | "planned"
  | "running"
  | "pausing"
  | "paused"
  | "cancelled"
  | "done"
  | "failed";

export type TaskStep = {
  title: string;
  status: "pending" | "running" | "done" | "failed";
  result: string;
  // Porque falhou
  note: string;
};

// Uma tarefa por etapas (GET /api/tasks)
export type Task = {
  id: number;
  goal: string;
  status: TaskStatus;
  steps: TaskStep[];
  report: string;
  error: string;
  created_at: number;
};

// Uma memória guardada (SQLite)
export type MemoryItem = {
  category: string;
  key: string;
  value: string;
};

// Uma conversa guardada no histórico
export type ConversationSummary = {
  id: string;
  title: string;
  // Momento da última mensagem (ms)
  updatedAt: number;
  // Quantas perguntas foram feitas
  turns: number;
  pinned: boolean;
  // Excerto encontrado por uma pesquisa (null se não houver)
  snippet: string | null;
};

// Estado do computador (GET /api/system)
export type SystemMetrics = {
  cpu: { percent: number; threads: number };
  ram: { percent: number; used_gb: number; total_gb: number };
  disk: {
    mount: string;
    percent: number;
    free_gb: number;
    total_gb: number;
  } | null;
  gpu: {
    name: string;
    percent: number | null;
    vram_used_gb: number | null;
    vram_total_gb: number | null;
    temperature: number | null;
  } | null;
};

// Estado do cofre Obsidian (GET /api/knowledge/graph)
export type KnowledgeStatus = "ok" | "empty" | "not_configured" | "missing";

// Uma nota do cofre: uma estrela no grafo
export type KnowledgeNode = {
  id: string;
  title: string;
  // conhecimento, projetos, tecnologia ou conceitos
  category: string;
  tags: string[];
  // Títulos das notas para onde esta nota liga
  links: string[];
  updated: string;
};

// Uma ligação [[ ]] entre duas notas
export type KnowledgeEdge = {
  source: string;
  target: string;
};

export type KnowledgeGraph = {
  status: KnowledgeStatus;
  message: string | null;
  nodes: KnowledgeNode[];
  edges: KnowledgeEdge[];
  stats: { notes: number; links: number; skipped: number };
};

// Uma nota inteira (GET /api/knowledge/note)
export type KnowledgeNote = {
  title: string;
  category: string;
  tags: string[];
  // Markdown, sem o cabeçalho
  content: string;
  links: string[];
  backlinks: string[];
  updated: string;
  truncated: boolean;
};

// Texto a pré-preencher no campo de escrita (atalhos da barra lateral)
export type Draft = {
  text: string;
  nonce: number;
};

// Eventos enviados pelo backend em POST /api/chat/stream
export type ChatEvent =
  | { type: "status"; state: string; iteration: number }
  | { type: "token"; text: string }
  | { type: "reset" }
  | { type: "tool_start"; name: string; arguments: Record<string, unknown> }
  | { type: "tool_end"; name: string; ok: boolean; result: string }
  | { type: "done"; response: string; options?: Choice[] }
  | { type: "error"; message: string };