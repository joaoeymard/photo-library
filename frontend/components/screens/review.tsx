"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Badge, Card, Input } from "@/components/ui/primitives";
import { ActionButton, Empty, PhotoCard, QueryStatus, Thumb, type Notify, type OpenPhoto } from "@/components/common";
import { count, send, type Photo } from "@/lib/api";
import { useQuery } from "@/lib/query";

type DuplicateGroup = { kind: string; recommended: number; similarity: number; photos: Photo[] };
type DuplicateResult = { groups: DuplicateGroup[]; truncated: boolean };
type Suggestion = { photo_id: number; name: string; source: string; confidence: number; path: string };
type Props = { revision: number; notify: Notify; open: OpenPhoto; changed: () => void };

export function Duplicates({ revision, notify, open, changed }: Props) {
  const [draft, setDraft] = useState(98);
  const [threshold, setThreshold] = useState(98);
  const { data, error, refresh } = useQuery<DuplicateResult>("/duplicates?threshold=" + threshold, revision);
  return <>
    <form className="toolbar" onSubmit={event => {
      event.preventDefault();
      if (draft === threshold) refresh();
      else setThreshold(draft);
    }}>
      <label htmlFor="similarity">Similaridade mínima</label>
      <Input id="similarity" type="range" min="90" max="100" step="0.1" value={draft} onChange={e => setDraft(Number(e.target.value))} />
      <output htmlFor="similarity">{draft.toLocaleString("pt-BR", { minimumFractionDigits: 1 })}%</output>
      <Button type="submit">Comparar fotos</Button>
    </form>
    <p>O SHA-256 identifica cópias exatas. O hash perceptual encontra imagens parecidas. A recomendação de manter usa resolução e nitidez.</p>
    {!data ? <QueryStatus error={error} retry={refresh} label="Comparando fotos…" /> : <>
      {data.truncated && <p className="warning">A lista atingiu o limite de resultados.</p>}
      {!data.groups.length && <Empty title="Nenhuma correspondência" description="Tente reduzir a similaridade mínima." />}
      {data.groups.map(group => <Card className="review-card" key={group.kind + group.photos.map(photo => photo.id).join("-")}>
        <h2>{group.kind === "exact" ? "Duplicata exata" : "Similaridade visual"}</h2>
        <p>{group.similarity.toLocaleString("pt-BR")}% de similaridade</p>
        <div className="dup-grid">{group.photos.map(photo => <div className="dupcard" key={photo.id}>
          {group.recommended === photo.id ? <Badge>Recomendação de manter</Badge> : <span className="meta">Revisar</span>}
          <PhotoCard photo={photo} open={open} />
          <span className="meta">Nitidez {photo.sharpness.toLocaleString("pt-BR")} · {photo.width} × {photo.height}</span>
          <ActionButton variant="destructive" notify={notify} action={async () => {
            if (!window.confirm(`Mover “${photo.name}” para a quarentena?`)) return;
            await send("/photos/" + photo.id + "/quarantine", "POST", { confirm: true });
            notify("Foto em quarentena");
            changed();
          }}>Quarentena</ActionButton>
        </div>)}</div>
      </Card>)}
    </>}
  </>;
}

export function Suggestions({ revision, notify, changed }: Omit<Props, "open">) {
  const { data, error, refresh } = useQuery<Suggestion[]>("/suggestions", revision);
  return <>
    <div className="toolbar">
      <ActionButton notify={notify} action={async () => {
        const result = await send<{ created: number }>("/suggestions/context", "POST", {});
        notify(`${count(result.created)} ${result.created === 1 ? "sugestão criada" : "sugestões criadas"}`);
        changed();
      }}>Sugerir tags por pasta e data</ActionButton>
    </div>
    {!data ? <QueryStatus error={error} retry={refresh} /> : !data.length ?
      <Empty title="Sem sugestões pendentes" description="Gere sugestões pelo contexto ou pelo Codex." /> :
      <Card className="review-card">{data.map(suggestion => <div className="suggestion-row"
        key={JSON.stringify([suggestion.photo_id, suggestion.name, suggestion.source])}>
        <Thumb id={suggestion.photo_id} className="suggest-thumb" />
        <div className="suggestion-label"><h3>{suggestion.name}</h3><p className="meta">{suggestion.path}</p>
          <Badge>{suggestion.source} · {suggestion.confidence.toLocaleString("pt-BR", { maximumFractionDigits: 2 })}</Badge>
        </div>
        {[true, false].map(accept => <ActionButton key={String(accept)} variant={accept ? "default" : "outline"}
          notify={notify} action={async () => {
            await send("/suggestions/resolve", "POST", { ...suggestion, accept });
            changed();
          }}>{accept ? "Aceitar" : "Rejeitar"}</ActionButton>)}
      </div>)}</Card>}
  </>;
}
