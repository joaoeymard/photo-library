"use client";

import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/primitives";
import {
  ActionButton, Chips, Empty, Pagination, PAGE_SIZE, PhotoCard, PhotoData, Preview, QueryStatus, SearchForm, Thumb,
  type Notify, type OpenPhoto,
} from "@/components/common";
import { count, errorMessage, send, type Photo, type PhotoPage, type Tag } from "@/lib/api";
import { useQuery } from "@/lib/query";
import { cn } from "@/lib/utils";

const GAP = 7;

function photoRows(items: Photo[], width: number) {
  const rows: { tiles: { photo: Photo; ratio: number }[]; height: number }[] = [];
  if (!width) return rows;
  const target = Math.max(100, Math.min(172, width / 3.6));
  let tiles: { photo: Photo; ratio: number }[] = [];
  let ratioSum = 0;
  for (const photo of items) {
    const ratio = photo.width > 0 && photo.height > 0 ? photo.width / photo.height : 1;
    tiles.push({ photo, ratio });
    ratioSum += ratio;
    const gutters = GAP * (tiles.length - 1);
    if (ratioSum * target + gutters >= width) {
      rows.push({ tiles, height: Math.max(1, (width - gutters) / ratioSum) });
      tiles = [];
      ratioSum = 0;
    }
  }
  if (tiles.length) rows.push({ tiles, height: target });
  return rows;
}

function Mosaic({ items, current, selected, onPhoto, onSelect }: {
  items: Photo[]; current: number; selected: Set<number>;
  onPhoto: (id: number) => void; onSelect: (id: number, checked: boolean) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useLayoutEffect(() => {
    const element = container.current;
    if (!element) return;
    setWidth(element.clientWidth);
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  const rows = useMemo(() => photoRows(items, width), [items, width]);

  return <div className="photo-mosaic" ref={container}>
    {rows.map(({ tiles, height }) => (
      <div className="mosaic-row" key={tiles[0].photo.id} style={{ height }}>
        {tiles.map(({ photo, ratio }) => (
          <div className={cn("mosaic-tile", current === photo.id && "is-current", selected.has(photo.id) && "is-checked")}
            key={photo.id} style={{ width: height * ratio }}>
            <button type="button" className="mosaic-photo" aria-pressed={current === photo.id}
              title={photo.name} aria-label={"Ver " + photo.name} onClick={() => onPhoto(photo.id)}>
              <Thumb id={photo.id} />
            </button>
            <input type="checkbox" className="mosaic-check" aria-label={"Selecionar " + photo.name}
              checked={selected.has(photo.id)} onChange={event => onSelect(photo.id, event.target.checked)} />
          </div>
        ))}
      </div>
    ))}
  </div>;
}

function Collections({ tags, tag, untagged, setFilter }: {
  tags: Tag[]; tag: string; untagged: boolean; setFilter: (tag: string, untagged?: boolean) => void;
}) {
  return <nav className="gallery-collections" aria-label="Filtros da galeria">
    <h2>Biblioteca</h2>
    <div className="collection-links">
      <Button className="collection-button" variant="ghost" aria-pressed={!tag && !untagged} onClick={() => setFilter("")}>Todas as fotos</Button>
      <Button className="collection-button" variant="ghost" aria-pressed={untagged} onClick={() => setFilter("", true)}>Sem tags</Button>
    </div>
    {tags.length > 0 && <>
      <h3>Tags</h3>
      <div className="collection-tags">{tags.map(item => (
        <Button className="collection-button" variant="ghost" key={item.id} title={item.name}
          aria-pressed={item.name === tag} onClick={() => setFilter(item.name)}>
          <span className="collection-name">{item.name}</span><span className="meta">{count(item.count)}</span>
        </Button>
      ))}</div>
    </>}
  </nav>;
}

type Props = { revision: number; open: OpenPhoto; notify: Notify; changed: () => void };
export function Gallery({ revision, initialTag, initialUntagged, open, notify, changed }: Props & {
  initialTag?: string; initialUntagged?: boolean;
}) {
  const [tag, setTag] = useState(initialTag ?? "");
  const [untagged, setUntagged] = useState(Boolean(initialUntagged));
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [current, setCurrent] = useState<number>();
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [bulkTag, setBulkTag] = useState("");
  const [searchReset, setSearchReset] = useState(0);
  const params = new URLSearchParams({ q: query, offset: String(offset), limit: String(PAGE_SIZE), untagged: String(untagged) });
  if (tag) params.set("tag", tag);
  const { data, error, refresh } = useQuery<PhotoPage>("/photos?" + params, revision);
  const { data: tags, error: tagError, refresh: retryTags } = useQuery<Tag[]>("/tags", revision);

  function changeFilter(nextTag: string, onlyUntagged = false) {
    setOffset(0);
    setCurrent(undefined);
    setTag(nextTag);
    setUntagged(onlyUntagged);
  }

  const index = data ? Math.max(0, data.items.findIndex(photo => photo.id === current)) : 0;
  const photo = data?.items[index];

  async function applyBulk() {
    const name = bulkTag.trim();
    if (!name) throw new Error("Informe uma tag.");
    let updated = 0;
    try {
      for (const id of selected) {
        await send("/photos/" + id + "/tags", "PUT", { add: [name] });
        updated++;
        setSelected(previous => {
          const remaining = new Set(previous);
          remaining.delete(id);
          return remaining;
        });
      }
    } catch (error) {
      throw new Error(`${count(updated)} fotos atualizadas. ${errorMessage(error)}`);
    } finally {
      if (updated) changed();
    }
    setBulkTag("");
    notify(`${count(updated)} ${updated === 1 ? "foto atualizada" : "fotos atualizadas"}`);
  }

  return <div className="gallery-workspace">
    <Collections tags={tags ?? []} tag={tag} untagged={untagged} setFilter={changeFilter} />
    <section className="gallery-stage">
      <SearchForm key={searchReset} initial={query} onSearch={value => {
        setQuery(value);
        setOffset(0);
        setCurrent(undefined);
      }} />
      <div className="gallery-stage-heading"><h2>{tag || (untagged ? "Sem tags" : "Todas as fotos")}</h2>
        {data && <span className="meta">{count(data.total)} {data.total === 1 ? "foto" : "fotos"}</span>}
      </div>
      {tagError && <QueryStatus error={tagError} retry={retryTags} />}
      {selected.size > 0 && <div className="gallery-bulk" aria-label="Ações para fotos selecionadas">
        <span>{count(selected.size)} {selected.size === 1 ? "selecionada" : "selecionadas"}</span>
        <Input placeholder="Tag para seleção" aria-label="Tag para seleção" value={bulkTag} onChange={e => setBulkTag(e.target.value)} />
        <ActionButton action={applyBulk} notify={notify} disabled={!bulkTag.trim()}>Adicionar em lote</ActionButton>
        <Button variant="outline" onClick={() => setSelected(new Set())}>Limpar seleção</Button>
      </div>}
      {!data ? <QueryStatus error={error} retry={refresh} /> : data.items.length === 0 ? (
        <Empty title="Nenhuma fotografia encontrada" description="Ajuste a busca ou escolha outra coleção.">
          <Button onClick={() => {
            changeFilter("");
            setQuery("");
            setSearchReset(value => value + 1);
            setSelected(new Set());
          }}>Limpar filtros</Button>
        </Empty>
      ) : <>
        <Mosaic items={data.items} current={photo!.id} selected={selected}
          onPhoto={id => {
            setCurrent(id);
            if (window.matchMedia("(max-width: 860px)").matches) open(id);
          }}
          onSelect={(id, checked) => setSelected(previous => {
            const next = new Set(previous);
            if (checked) next.add(id);
            else next.delete(id);
            return next;
          })} />
        <Pagination offset={offset} total={data.total} onPage={next => { setOffset(next); setCurrent(undefined); }} />
      </>}
    </section>
    {photo && data && <section className="gallery-inspector" aria-label="Prévia da fotografia">
      <div className="preview-header"><h2>Prévia</h2><div className="preview-controls">
        <Button variant="outline" aria-label="Foto anterior" disabled={index === 0}
          onClick={() => setCurrent(data.items[index - 1].id)}>←</Button>
        <Button variant="outline" aria-label="Próxima foto" disabled={index === data.items.length - 1}
          onClick={() => setCurrent(data.items[index + 1].id)}>→</Button>
      </div></div>
      <Preview key={photo.id} photo={photo} />
      <div className="preview-details">
        <h3>{photo.name}</h3><PhotoData photo={photo} /><code className="preview-path">{photo.path}</code>
        <Chips tags={photo.tags} />
        <Button variant="outline" onClick={() => open(photo.id)}>Abrir detalhes ↗</Button>
      </div>
    </section>}
  </div>;
}

export function Quarantine({ revision, open }: Pick<Props, "revision" | "open">) {
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const params = new URLSearchParams({ q: query, offset: String(offset), limit: String(PAGE_SIZE), status: "quarantined" });
  const { data, error, refresh } = useQuery<PhotoPage>("/photos?" + params, revision);
  return <>
    <SearchForm initial={query} onSearch={value => { setQuery(value); setOffset(0); }} />
    {!data ? <QueryStatus error={error} retry={refresh} /> : data.items.length > 0 ? <>
      <p>{count(data.total)} {data.total === 1 ? "fotografia" : "fotografias"}</p>
      <div className="grid">{data.items.map(photo => <PhotoCard key={photo.id} photo={photo} open={open} />)}</div>
      <Pagination offset={offset} total={data.total} onPage={setOffset} />
    </> : <Empty title={query ? "Nenhuma fotografia encontrada" : "Quarentena vazia"}
      description={query ? "Tente outro termo de busca." : "As fotos movidas para a quarentena aparecerão aqui."}>
      {offset > 0 && <Button onClick={() => setOffset(0)}>Voltar à primeira página</Button>}
    </Empty>}
  </>;
}
