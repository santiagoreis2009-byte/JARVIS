import { useEffect, useRef, useState } from "react";
import { API_URL } from "../services/api";
import "./ReminderAlerts.css";

type Reminder = {
  id: number;
  text: string;
  due_at: number;
};

const CHECK_EVERY_MS = 10_000;

// Pergunta ao backend, de tempos a tempos, se há lembretes na hora
export default function ReminderAlerts() {
  const [items, setItems] = useState<Reminder[]>([]);
  const notified = useRef(new Set<number>());

  useEffect(() => {
    if ("Notification" in window && Notification.permission === "default") {
      void Notification.requestPermission();
    }

    async function check() {
      try {
        const response = await fetch(`${API_URL}/api/reminders/due`);
        if (!response.ok) return;

        const due: Reminder[] = await response.json();
        setItems(due);

        for (const item of due) {
          if (notified.current.has(item.id)) continue;
          notified.current.add(item.id);

          if ("Notification" in window && Notification.permission === "granted") {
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

  if (items.length === 0) return null;

  return (
    <div className="reminder-alerts" role="alert">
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
