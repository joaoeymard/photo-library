export type Photo = {
  id: number;
  name: string;
  path: string;
  width: number;
  height: number;
  size: number;
  captured: string | null;
  storage: string;
  status: string;
  sharpness: number;
  tags: string[];
};
export type PhotoPage = { total: number; items: Photo[] };
export type Tag = { id: number; name: string; count: number; cover: number | null };
export type Stats = { photos: number; tags: number; untagged: number; quarantine: number; exiftool: boolean };

export async function request<T>(path: string, init: RequestInit = {}) {
  const response = await fetch("/api" + path, init);
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : `A solicitação falhou (${response.status}).`);
  }
  return response.json() as Promise<T>;
}

export function send<T = unknown>(path: string, method: string, body?: unknown) {
  return request<T>(path, {
    method,
    ...(body === undefined ? {} : {
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  });
}

export function photoURL(id: number, source: "thumb" | "preview") {
  return `/api/photos/${id}/${source}`;
}

export const count = (number: number) => number.toLocaleString("pt-BR");
export const errorMessage = (error: unknown) => error instanceof Error ? error.message : "Ocorreu um erro.";
