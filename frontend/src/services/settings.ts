import { API_URL } from "./api";

export type SystemSettings = {
  model: string;
  models: string[];
  autostart: boolean;
  autostartSupported: boolean;
};

async function request(init?: RequestInit): Promise<SystemSettings> {
  const response = await fetch(`${API_URL}/api/settings`, init);
  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : `Erro do servidor (${response.status})`,
    );
  }

  return data as SystemSettings;
}

export const fetchSystemSettings = () => request();

export const saveSystemSettings = (changes: {
  model?: string;
  autostart?: boolean;
}) =>
  request({
    method: "PUT",
    headers: { "Content-Type": "application/json", "X-Jarvis": "1" },
    body: JSON.stringify(changes),
  });
