"use client";

import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";

type Entry = { id: number; action: string; at: string };
type Result = { entries: Entry[] } | { error: string };
type Details = { preview: string; truncated: boolean };

function HistoryEntry({ entry }: { entry: Entry }) {
  const [details, setDetails] = useState<Details>();
  const [loading, setLoading] = useState(false);
  const [failed, setFailed] = useState(false);
  const url = "/api/history/" + entry.id;

  async function load() {
    if (loading || details) return;
    setLoading(true);
    setFailed(false);
    try {
      const response = await fetch(url);
      if (!response.ok) throw new Error("Falha ao carregar os detalhes.");
      setDetails(await response.json());
    } catch {
      setFailed(true);
    } finally {
      setLoading(false);
    }
  }

  return (
    <article className="rounded-xl border border-border bg-card p-4 text-card-foreground">
      <h3>{entry.action}</h3>
      <p className="meta">{entry.at} UTC</p>
      <details onToggle={(event) => {
        if (event.currentTarget.open && !failed) void load();
      }}>
        <summary>Ver detalhes</summary>
        {loading && <p role="status">Carregando detalhes…</p>}
        {failed && <Button type="button" variant="outline" onClick={load}>Tentar novamente</Button>}
        {details?.truncated && (
          <Button asChild variant="outline">
            <a href={url + "?download=true"} download>Baixar registro completo</a>
          </Button>
        )}
        {details && <pre tabIndex={0}>{details.preview}{details.truncated ? "\n…" : ""}</pre>}
      </details>
    </article>
  );
}

export function History() {
  const [result, setResult] = useState<Result>();
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch("/api/history?summary=true", { signal: controller.signal });
        if (!response.ok) throw new Error("Não foi possível carregar o histórico.");
        const entries: Entry[] = await response.json();
        if (!controller.signal.aborted) setResult({ entries });
      } catch (error) {
        if (!controller.signal.aborted) {
          setResult({ error: error instanceof Error ? error.message : "Erro ao carregar o histórico." });
        }
      }
    }
    void load();
    return () => controller.abort();
  }, [attempt]);

  if (!result) return <p role="status">Carregando histórico…</p>;
  if ("error" in result) return (
    <div className="panel">
      <p role="alert">{result.error}</p>
      <Button type="button" variant="outline" onClick={() => {
        setResult(undefined);
        setAttempt(value => value + 1);
      }}>Tentar novamente</Button>
    </div>
  );
  if (!result.entries.length) return (
    <div className="empty">
      <h2>Sem operações registradas</h2>
      <p>O histórico aparecerá depois da primeira indexação.</p>
    </div>
  );
  return (
    <div className="history-list">
      {result.entries.map((entry) => <HistoryEntry entry={entry} key={entry.id} />)}
    </div>
  );
}
