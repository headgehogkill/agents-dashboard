import type { ActivitiesData, Agent, DigestKind, Run } from "./types";

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const detail = payload?.detail;
    const message = typeof detail === "string" ? detail : `Ошибка HTTP ${response.status}`;
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

export const api = {
  agents: () => request<Agent[]>("/api/agents"),
  runs: () => request<Run[]>("/api/runs?limit=50"),
  run: (id: string) => request<Run>(`/api/runs/${id}`),
  activities: () => request<ActivitiesData>("/api/activities/today"),
  artifactText: async (url: string) => {
    const response = await fetch(url);
    if (!response.ok) throw new Error("Не удалось загрузить содержимое отчёта");
    return response.text();
  },
  createDigest: (kind: DigestKind) =>
    request<Run>("/api/runs", {
      method: "POST",
      body: JSON.stringify({
        agent_id: "personal-assistant",
        action: "digest",
        params: { kind },
      }),
    }),
};
