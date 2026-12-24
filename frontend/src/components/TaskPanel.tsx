import { useCallback, useEffect, useState } from "react";

import "./TaskPanel.css";
import Markdown from "./Markdown";
import {
  createTask,
  deleteTask,
  fetchTasks,
  taskCommand,
} from "../services/tasks";
import type { Task, TaskStatus, TaskStep } from "../types";

const REFRESH_MS = 2000;

const TASK_TEXT: Record<TaskStatus, string> = {
  planned: "Plano por aprovar",
  running: "A executar",
  pausing: "A pausar no fim da etapa",
  paused: "Em pausa",
  cancelled: "Interrompida",
  done: "Concluída",
  failed: "Concluída com falhas",
};

const STEP_TEXT: Record<TaskStep["status"], string> = {
  pending: "Por fazer",
  running: "Em curso",
  done: "Feita",
  failed: "Falhou",
};

function TaskPanel() {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [goal, setGoal] = useState("");
  const [planning, setPlanning] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(
    () =>
      fetchTasks()
        .then(setTasks)
        .catch(() => {
          setError(
            "Não consegui ler as tarefas. Confirma que o backend está ligado.",
          );
        }),
    [],
  );

  useEffect(() => {
    void load();

    const timer = window.setInterval(() => void load(), REFRESH_MS);

    return () => window.clearInterval(timer);
  }, [load]);

  async function run(action: () => Promise<unknown>) {
    setError("");

    try {
      await action();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Algo correu mal.");
    }

    await load();
  }

  async function plan() {
    const text = goal.trim();

    if (text.length < 3 || planning) return;

    setPlanning(true);

    await run(async () => {
      await createTask(text);
      setGoal("");
    });

    setPlanning(false);
  }

  return (
    <section className="tasks-view">
      <h2>Tarefas</h2>

      <div className="tasks-new">
        <textarea
          aria-label="Descrição da tarefa"
          placeholder="Analisa este projeto, identifica os problemas e propõe correções"
          value={goal}
          maxLength={1000}
          rows={2}
          onChange={(event) => setGoal(event.target.value)}
        />

        <button
          type="button"
          className="ghost-button"
          disabled={planning || goal.trim().length < 3}
          onClick={plan}
        >
          {planning ? "A planear…" : "Criar plano"}
        </button>
      </div>

      {error && <p className="tasks-error" role="alert">{error}</p>}

      {tasks.map((task) => {
        const active = task.status === "running" || task.status === "pausing";
        const done = task.steps.filter((step) => step.status === "done").length;

        return (
          <article key={task.id} className={`task-card ${task.status}`}>
            <header>
              <h3>{task.goal}</h3>
              <span className="task-status">
                {TASK_TEXT[task.status]} ({done} de {task.steps.length})
              </span>
            </header>

            <progress value={done} max={task.steps.length} />

            <ol>
              {task.steps.map((step, index) => (
                <li key={index} className={step.status}>
                  <details>
                    <summary>
                      <span>{step.title}</span>
                      <small>{STEP_TEXT[step.status]}</small>
                    </summary>

                    {step.note && <p className="tasks-error">{step.note}</p>}
                    <pre>{step.result || "Ainda sem resultado."}</pre>
                  </details>
                </li>
              ))}
            </ol>

            {task.error && <p className="tasks-error">{task.error}</p>}

            {task.report && (
              <div className="task-report bubble md">
                <Markdown text={task.report} />
              </div>
            )}

            <div className="task-buttons">
              {!active && task.status !== "done" && (
                <button
                  type="button"
                  className="ghost-button"
                  onClick={() => run(() => taskCommand(task.id, "start"))}
                >
                  {task.status === "planned"
                    ? "Executar plano"
                    : task.status === "failed"
                      ? "Repetir o que falhou"
                      : "Retomar"}
                </button>
              )}

              {task.status === "running" && (
                <button
                  type="button"
                  className="ghost-button"
                  onClick={() => run(() => taskCommand(task.id, "pause"))}
                >
                  Pausar
                </button>
              )}

              {(active || task.status === "paused") && (
                <button
                  type="button"
                  className="ghost-button"
                  onClick={() => run(() => taskCommand(task.id, "cancel"))}
                >
                  Interromper
                </button>
              )}

              {!active && (
                <button
                  type="button"
                  className="ghost-button"
                  onClick={() => run(() => deleteTask(task.id))}
                >
                  Apagar
                </button>
              )}
            </div>
          </article>
        );
      })}
    </section>
  );
}

export default TaskPanel;
