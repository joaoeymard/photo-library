"use client";

import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/primitives";
import { count, errorMessage, photoURL, type Photo } from "@/lib/api";

export type Notify = (message: string, error?: boolean) => void;
export type OpenPhoto = (id: number) => void;

export function Empty({ title, description, children }: { title: string; description?: string; children?: ReactNode }) {
  return <div className="empty"><h2>{title}</h2>{description && <p>{description}</p>}{children}</div>;
}

export function QueryStatus({ error, retry, label = "Carregando…" }: { error?: string; retry?: () => void; label?: string }) {
  if (!error) return <p role="status">{label}</p>;
  return <div className="warning" role="alert"><p>{error}</p>{retry && <Button variant="outline" onClick={retry}>Tentar novamente</Button>}</div>;
}

export function SearchForm({ initial, onSearch }: { initial: string; onSearch: (value: string) => void }) {
  const [draft, setDraft] = useState(initial);
  const label = "Buscar por nome, tag ou data";
  return (
    <form className="gallery-search" onSubmit={event => { event.preventDefault(); onSearch(draft.trim()); }}>
      <Input type="search" placeholder={label} aria-label={label} value={draft} onChange={e => setDraft(e.target.value)} />
      <Button variant="outline" type="submit">Buscar</Button>
    </form>
  );
}

export function Thumb({ id, alt = "", className }: { id: number; alt?: string; className?: string }) {
  const [failed, setFailed] = useState(false);
  if (failed) return <span className={className} data-missing-image="" aria-label={alt || undefined} />;
  return <img className={className} src={photoURL(id, "thumb")} alt={alt} loading="lazy" decoding="async" onError={() => setFailed(true)} />;
}

export function Preview({ photo }: { photo: Photo }) {
  const [source, setSource] = useState<"preview" | "thumb" | "unavailable">("preview");
  return (
    <div className="preview-image">
      {source !== "unavailable" && <img src={photoURL(photo.id, source)} alt={photo.name}
        onError={() => setSource(source === "preview" ? "thumb" : "unavailable")} />}
      {source !== "preview" && <span className="preview-unavailable" role="status">
        {source === "thumb" ? "Mostrando a miniatura. Prévia do original indisponível." : "Prévia e miniatura indisponíveis."}
      </span>}
    </div>
  );
}

export function Chips({ tags }: { tags: string[] }) {
  return tags.length > 0 && <div className="chips">{tags.map(tag => <span className="chip" key={tag}>{tag}</span>)}</div>;
}

export function PhotoData({ photo, storage = false }: { photo: Photo; storage?: boolean }) {
  const size = photo.size >= 1e6
    ? (photo.size / 1e6).toLocaleString("pt-BR", { maximumFractionDigits: 2 }) + " MB"
    : count(Math.round(photo.size / 1e3)) + " KB";

  return (
    <dl className="preview-data">
      <div><dt>Dimensões</dt><dd>{photo.width} × {photo.height} px</dd></div>
      <div><dt>Tamanho</dt><dd>{size}</dd></div>
      {photo.captured && <div><dt>Data</dt><dd>{photo.captured}</dd></div>}
      {storage && <div><dt>Metadados</dt><dd>{photo.storage === "embedded" ? "Incorporados" : photo.storage === "sidecar" ? "Arquivo XMP" : photo.storage}</dd></div>}
    </dl>
  );
}

export function PhotoCard({ photo, open }: { photo: Photo; open: OpenPhoto }) {
  return <button type="button" className="photo" onClick={() => open(photo.id)}>
    <Thumb id={photo.id} />
    <div className="info"><div className="filename">{photo.name}</div>
      <div className="meta">{photo.captured || photo.width + " × " + photo.height}</div>
      <Chips tags={photo.tags.slice(0, 4)} />
    </div>
  </button>;
}

export const PAGE_SIZE = 60;
export function Pagination({ offset, total, onPage }: { offset: number; total: number; onPage: (offset: number) => void }) {
  return <nav className="paging" aria-label="Paginação das fotografias">
    <Button variant="outline" disabled={offset === 0} onClick={() => onPage(Math.max(0, offset - PAGE_SIZE))}>← Anterior</Button>
    <span className="meta">{count(offset + 1)}–{count(Math.min(offset + PAGE_SIZE, total))} de {count(total)}</span>
    <Button variant="outline" disabled={offset + PAGE_SIZE >= total} onClick={() => onPage(offset + PAGE_SIZE)}>Próxima →</Button>
  </nav>;
}

export function ActionButton({ action, notify, ...props }: Omit<React.ComponentProps<typeof Button>, "onClick"> & {
  action: () => Promise<void>; notify: Notify;
}) {
  const [busy, setBusy] = useState(false);
  return <Button {...props} disabled={busy || props.disabled} onClick={async () => {
    setBusy(true);
    try { await action(); }
    catch (error) { notify(errorMessage(error), true); }
    finally { setBusy(false); }
  }} />;
}
