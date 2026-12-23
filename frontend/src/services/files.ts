import { API_URL } from "./api";

export async function uploadFile(file: File): Promise<string> {
  const body = new FormData();
  body.append("file", file);

  const response = await fetch(`${API_URL}/api/files`, {
    method: "POST",
    headers: { "X-Jarvis": "1" },
    body,
  });

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new Error(
      typeof data.detail === "string" ? data.detail : "Não consegui carregar.",
    );
  }

  return data.name;
}
