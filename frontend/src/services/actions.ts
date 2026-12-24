import { API_URL } from "./api";
import type { ActionRecord } from "../types";

export async function fetchActions(): Promise<ActionRecord[]> {
  const response = await fetch(`${API_URL}/api/actions`);

  if (!response.ok) {
    throw new Error(`Erro do servidor (${response.status})`);
  }

  return (await response.json()) as ActionRecord[];
}

export async function clearActions(): Promise<void> {
  const response = await fetch(`${API_URL}/api/actions`, { method: "DELETE" });

  if (!response.ok) {
    throw new Error(`Erro do servidor (${response.status})`);
  }
}
