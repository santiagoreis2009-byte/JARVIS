import { useEffect, useRef, useState } from "react";
import { API_URL } from "../services/api";
import { getSettings } from "../settings";
import "./ReminderAlerts.css";

type Reminder = {
  id: number;
  text: string;
  due_at: number;
};

const CHECK_EVERY_MS = 5_000;
const TASK_PREFIX = "Tarefa: ";


type TaskResult = {
  id: number;
  command: string;
  result: string;
};

// Pergunta ao backend, de tempos a tempos, se há lembretes na hora
export default function ReminderAlerts() {
  const [items, setItems] = useState<Reminder[]>([]);
  const notified = useRef(new Set<number>());
  const [results, setResults] = useState<TaskResult[]>([]);
  const running = useRef(false);

  // Executa em segundo plano: nada aparece no chat
  async function runTask(id: number) {
    if (running.current) return;
    running.current = true;

    try {
      const response = await fetch(`${API_URL}/api/reminders/${id}/run`, {
        method: "POST",
      });

      if (response.ok) {
        const data = await response.json();
        setResults((current) => [...current, { id, ...data }]);
      }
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
        const task = all.find((item) => item.text.startsWith(TASK_PREFIX));
        setItems(due);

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
    } catch {
      // Fica no ecrã para tentar outra vez
    }
  }

  if (items.length === 0 && results.length === 0) return null;

  return (
    <div className="reminder-alerts" role="alert">
      {results.map((done) => (
        <div className="reminder-alert" key={`task-${done.id}`}>
          <div style={{ whiteSpace: "pre-wrap", maxHeight: 200, overflow: "auto" }}>
            {done.command}
            <small>{done.result}</small>
          </div>
          <button
            type="button"
            onClick={() =>
              setResults((current) => current.filter((r) => r.id !== done.id))
            }
          >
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
