import { API_URL } from "./api";
import type { Task } from "../types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}/api/tasks${path}`, init);

  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as {
      detail?: unknown;
    } | null;

    throw new Error(
      typeof body?.detail === "string"
        ? body.detail
        : `Erro do servidor (${response.status})`,
    );
  }

  return (await response.json()) as T;
}

export const fetchTasks = () => request<Task[]>("");

export const createTask = (goal: string) =>
  request<Task>("", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ goal }),
  });

export const taskCommand = (id: number, command: "start" | "pause" | "cancel") =>
  request<unknown>(`/${id}/${command}`, { method: "POST" });

export const deleteTask = (id: number) =>
  request<unknown>(`/${id}`, { method: "DELETE" });
