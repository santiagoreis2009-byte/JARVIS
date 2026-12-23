import { useEffect, useRef, useState } from "react";
import { API_URL } from "../services/api";
import { getSettings } from "../settings";
import "./ReminderAlerts.css";

type Reminder = {
  id: number;
  text: string;
  due_at: number;
  status: "pending" | "running" | "done" | "failed";
  result: string | null;
};

const CHECK_EVERY_MS = 5_000;
const TASK_PREFIX = "Tarefa: ";

// Pergunta ao backend, de tempos a tempos, se há lembretes na hora
export default function ReminderAlerts() {
  const [items, setItems] = useState<Reminder[]>([]);
  const notified = useRef(new Set<number>());
  const [finished, setFinished] = useState<Reminder[]>([]);
  const running = useRef(false);

  // Executa em segundo plano: nada aparece no chat
  async function runTask(id: number) {
    if (running.current) return;
    running.current = true;

    try {
      // O resultado fica guardado no backend e chega na próxima volta
      await fetch(`${API_URL}/api/reminders/${id}/run`, { method: "POST" });
    } catch {
      // Backend desligado: tenta outra vez na próxima volta
    } finally {
      running.current = false;
    }
  }

  useEffect(() => {
    if (
      getSettings().notifications &&
      "Notification" in window &&
      Notification.permission === "default"
    ) {
      void Notification.requestPermission();
    }

    async function check() {
      try {
        const response = await fetch(`${API_URL}/api/reminders/due`);
        if (!response.ok) return;

        const all: Reminder[] = await response.json();
        const due = all.filter((item) => !item.text.startsWith(TASK_PREFIX));
        const tasks = all.filter((item) => item.text.startsWith(TASK_PREFIX));
        const task = tasks.find((item) => item.status === "pending");
        setItems(due);
        setFinished(
          tasks.filter(
            (item) => item.status === "done" || item.status === "failed",
          ),
        );

        if (task) void runTask(task.id);

        for (const item of due) {
          if (notified.current.has(item.id)) continue;
          notified.current.add(item.id);

          if (
            getSettings().notifications &&
            "Notification" in window &&
            Notification.permission === "granted"
          ) {
            new Notification("JARVIS: lembrete", { body: item.text });
          }
        }
      } catch {
        // Backend desligado: tenta outra vez na próxima volta
      }
    }

    void check();
    const timer = window.setInterval(check, CHECK_EVERY_MS);

    return () => window.clearInterval(timer);
  }, []);

  async function close(id: number) {
    try {
      await fetch(`${API_URL}/api/reminders/${id}/done`, { method: "POST" });
      setItems((current) => current.filter((item) => item.id !== id));
      setFinished((current) => current.filter((item) => item.id !== id));
    } catch {
      // Fica no ecrã para tentar outra vez
    }
  }

  async function retry(id: number) {
    try {
      await fetch(`${API_URL}/api/reminders/${id}/retry`, { method: "POST" });
      setFinished((current) => current.filter((item) => item.id !== id));
    } catch {
      // Fica no ecrã para tentar outra vez
    }
  }

  if (items.length === 0 && finished.length === 0) return null;

  return (
    <div className="reminder-alerts" role="alert">
      {finished.map((task) => (
        <div className="reminder-alert" key={`task-${task.id}`}>
          <div style={{ whiteSpace: "pre-wrap", maxHeight: 200, overflow: "auto" }}>
            {task.status === "failed" && "Falhou: "}
            {task.text.slice(TASK_PREFIX.length)}
            <small>{task.result}</small>
          </div>
          {task.status === "failed" && (
            <button
              type="button"
              title="Pode repetir ações que já tenham sido feitas"
              onClick={() => retry(task.id)}
            >
              Tentar de novo
            </button>
          )}
          <button type="button" onClick={() => close(task.id)}>
            OK
          </button>
        </div>
      ))}
      {items.map((item) => (
        <div className="reminder-alert" key={item.id}>
          <div>
            {item.text}
            <small>
              {new Date(item.due_at * 1000).toLocaleTimeString("pt-PT", {
                hour: "2-digit",
                minute: "2-digit",
              })}
            </small>
          </div>
          <button type="button" onClick={() => close(item.id)}>
            OK
          </button>
        </div>
      ))}
    </div>
  );
}
