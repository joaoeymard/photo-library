"use client";

import { useCallback, useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, Input } from "@/components/ui/primitives";
import { QueryStatus, type Notify } from "@/components/common";
import { count, errorMessage, request, send, type Stats } from "@/lib/api";

type Folder = { id: number; path: string; count: number };
type Job = {
  id: string; path: string; status: string; source?: string; phase?: string;
  done?: number; total?: number; current?: string; folders_seen?: number; files_found?: number;
  recent_folders?: string[]; error?: string;
  result?: { indexed: number; unchanged: number; error_count?: number; errors?: unknown[]; walk_errors?: unknown[] };
};

async function loadJobs(signal?: AbortSignal) {
  const [jobs, response] = await Promise.all([
    request<Job[]>("/jobs", { signal }),
    fetch("/static/cli-scan.json", { cache: "no-store", signal }),
  ]);
  if (response.status === 404) return jobs;
  if (!response.ok) throw new Error("Falha ao consultar a indexação pela CLI.");
  return [await response.json() as Job, ...jobs];
}

function JobCard({ job, folder }: { job: Job; folder?: Folder }) {
  const running = job.status === "running";
  const locating = running && job.source !== "cli" && (job.phase === "discovery" || !job.total);
  const indexed = running && job.source !== "cli" && !locating;
  const result = job.result;
  const errors = (result?.errors ?? []).concat(result?.walk_errors ?? []);
  const errorCount = result?.error_count ?? errors.length;
  const failed = job.status === "failed" || Boolean(errorCount);
  const label = running
    ? (job.source === "cli" ? "Indexando pela CLI" : locating ? "Localizando" : "Indexando")
    : (job.status === "failed" ? "Falhou" : failed ? "Com erros" : "Concluída");

  let status = job.error;
  if (running && job.source === "cli") status = folder
    ? `${count(folder.count)} imagens no catálogo · execução em andamento` : "Execução em andamento…";
  else if (locating) status = job.folders_seen
    ? `${count(job.folders_seen)} pastas visitadas · ${count(job.files_found ?? 0)} imagens encontradas` : "Localizando arquivos…";
  else if (indexed) {
    status = `${count(job.done ?? 0)} de ${count(job.total ?? 0)} arquivos processados`;
    if (job.current) status += " · " + job.current + "…";
  } else if (result) {
    status = `${count(result.indexed)} indexadas · ${count(result.unchanged)} inalteradas · ${count(errorCount)} erros`;
  }

  return <article className="library-scan">
    <div className="library-scan-header"><h3 className="library-path">{job.path}</h3>
      <span className="library-status" data-state={running ? "running" : failed ? "error" : "done"}>{label}</span>
    </div>
    {status && <p className={indexed ? "library-scan-status-line" : ""} title={indexed ? status : undefined}>{status}</p>}
    {running && <progress aria-label={"Progresso da indexação de " + job.path}
      max={indexed ? job.total : undefined} value={indexed ? job.done ?? 0 : undefined} />}
    {locating && !!job.recent_folders?.length && <ol className="library-recent" aria-label="Últimas pastas visitadas">
      {job.recent_folders.map((path, index) => <li key={path + index}>
        <span>{index === 0 ? "Última pasta visitada" : "Visitada"}</span>
        <code>{path === "." ? job.path : path}</code>
      </li>)}
    </ol>}
    {!running && errors.length > 0 && <details className="library-errors">
      <summary>Ver erros</summary>
      <pre tabIndex={0}>{JSON.stringify(errors.slice(0, 30), null, 2)}</pre>
      {errors.length > 30 && <Button variant="outline" onClick={() => {
        const url = URL.createObjectURL(new Blob([JSON.stringify(errors, null, 2)], { type: "application/json" }));
        const link = document.createElement("a");
        link.href = url;
        link.download = "erros-indexacao.json";
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      }}>Baixar lista de erros</Button>}
    </details>}
  </article>;
}

export function Libraries({ revision, notify, onStats }: { revision: number; notify: Notify; onStats: (stats: Stats) => void }) {
  const [folders, setFolders] = useState<Folder[]>();
  const [jobs, setJobs] = useState<Job[]>([]);
  const [error, setError] = useState<string>();
  const [path, setPath] = useState("");
  const [starting, setStarting] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const refresh = useCallback(() => setAttempt(value => value + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let timer: ReturnType<typeof setTimeout>;
    let active = false;
    async function poll() {
      try {
        const [nextFolders, nextJobs, stats] = await Promise.all([
          request<Folder[]>("/libraries", { signal }), loadJobs(signal), request<Stats>("/stats", { signal }),
        ]);
        if (signal.aborted) return;
        setFolders(nextFolders);
        setJobs(nextJobs);
        setError(undefined);
        onStats(stats);
        active = nextJobs.some(job => job.status === "running");
      } catch (error) {
        if (!signal.aborted) setError(errorMessage(error));
      } finally {
        if (!signal.aborted && active) timer = setTimeout(poll, 1500);
      }
    }
    void poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [attempt, revision, onStats]);

  const running = jobs.some(job => job.status === "running");
  async function start(folder: string) {
    if (starting || !folder.trim()) return;
    setStarting(true);
    try {
      if ((await loadJobs()).some(job => job.status === "running")) throw new Error("Já há uma indexação em andamento.");
      await send("/scan", "POST", { path: folder.trim() });
      setPath("");
      notify("Indexação iniciada");
      refresh();
    } catch (error) {
      notify(errorMessage(error), true);
    } finally {
      setStarting(false);
    }
  }

  return <>
    {error && <QueryStatus error={error} retry={refresh} />}
    <div className="library-layout">
      <div className="library-column">
        <Card className="library-add"><h2>Adicionar pasta</h2>
          <p>Informe o caminho da pasta. As fotos permanecem no local original.</p>
          <form className="library-add-fields" onSubmit={event => { event.preventDefault(); void start(path); }}>
            <Input value={path} onChange={event => setPath(event.target.value)}
              placeholder="Caminho absoluto da pasta" aria-label="Caminho absoluto da pasta" required />
            <Button type="submit" disabled={running || starting || !path.trim()}>Indexar pasta</Button>
          </form>
        </Card>
        <Card><h2>Pastas cadastradas</h2>
          {!folders ? !error && <QueryStatus /> : folders.length ? folders.map(folder => <div className="library-row" key={folder.id}>
            <div className="library-source"><h3 className="library-path">{folder.path}</h3>
              <p>{count(folder.count)} {folder.count === 1 ? "fotografia" : "fotografias"}</p></div>
            <Button variant="outline" disabled={running || starting} onClick={() => void start(folder.path)}>Reindexar</Button>
          </div>) : <p>Nenhuma pasta cadastrada.</p>}
        </Card>
      </div>
      <Card><h2>Atividade de indexação</h2>
        <div className="library-scans">{jobs.length
          ? jobs.map(job => <JobCard key={job.id} job={job} folder={folders?.find(folder => folder.path === job.path)} />)
          : <p>As tarefas de indexação aparecem aqui.</p>}
        </div>
      </Card>
    </div>
  </>;
}
