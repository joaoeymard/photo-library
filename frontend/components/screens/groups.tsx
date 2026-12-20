"use client";

import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle, Input } from "@/components/ui/primitives";
import { Empty, QueryStatus, Thumb, type Notify } from "@/components/common";
import { count, errorMessage, request, send, type PhotoPage, type Tag } from "@/lib/api";
import { useQuery } from "@/lib/query";

const fold = (value: string) => value.toLocaleLowerCase("pt-BR").normalize("NFD").replace(/\p{Diacritic}/gu, "");

let activePreviews = 0;
const previewQueue: (() => void)[] = [];

function queuePreview(task: () => Promise<void>) {
  const next = () => {
    activePreviews++;
    void task().finally(() => {
      activePreviews--;
      previewQueue.shift()?.();
    });
  };
  if (activePreviews < 4) next();
  else previewQueue.push(next);
}

function GroupPreview({ tag }: { tag: Tag }) {
  const element = useRef<HTMLDivElement>(null);
  const [photos, setPhotos] = useState<number[]>();

  useEffect(() => {
    if (!element.current || tag.count <= 1) return;
    const controller = new AbortController();
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return;
      observer.disconnect();
      queuePreview(async () => {
        if (controller.signal.aborted) return;
        const params = new URLSearchParams({ tag: tag.name, limit: "8" });
        try {
          const { items } = await request<PhotoPage>("/photos?" + params, { signal: controller.signal });
          if (!controller.signal.aborted) setPhotos(items.map(photo => photo.id));
        } catch {
          // Keep the cover if a preview request fails.
        }
      });
    }, { rootMargin: "180px" });
    observer.observe(element.current);
    return () => { observer.disconnect(); controller.abort(); };
  }, [tag.count, tag.name]);

  const ids = photos ?? (tag.cover ? [tag.cover] : []);
  return <div className="group-mosaic" ref={element} data-count={ids.length} aria-hidden="true">
    {ids.length ? ids.map(id => <Thumb key={id} id={id} />) : <span className="group-placeholder">Sem fotos</span>}
  </div>;
}

type Edit = { tag: Tag; action: "edit" | "delete" };
export function Groups({ manage, revision, onAlbum, notify, changed }: {
  manage: boolean; revision: number; onAlbum: (name: string) => void; notify: Notify; changed: () => void;
}) {
  const { data, error, refresh } = useQuery<Tag[]>("/tags", revision);
  const [term, setTerm] = useState("");
  const [newTag, setNewTag] = useState("");
  const [edit, setEdit] = useState<Edit>();
  const [name, setName] = useState("");
  const [feedback, setFeedback] = useState("");
  const [busy, setBusy] = useState(false);
  const [creating, setCreating] = useState(false);
  const visible = data?.filter(tag => fold(tag.name).includes(fold(term.trim()))) ?? [];
  const label = manage ? "Buscar tag" : "Buscar álbum";
  const existing = edit?.action === "edit" && data?.find(item => item.id !== edit.tag.id && fold(item.name) === fold(name.trim()));

  async function create() {
    if (!newTag.trim() || creating) return;
    setCreating(true);
    try {
      await send("/tags", "POST", { name: newTag.trim() });
      setNewTag("");
      notify("Tag criada");
      changed();
    } catch (error) {
      notify(errorMessage(error), true);
    } finally {
      setCreating(false);
    }
  }

  async function save() {
    if (!edit || busy) return;
    setBusy(true);
    setFeedback("");
    try {
      const path = "/tags/" + edit.tag.id;
      if (edit.action === "delete") await send(path + "?confirm=true", "DELETE");
      else await send(path, "PUT", { name: name.trim() });
      notify(edit.action === "delete" ? "Tag apagada" : existing ? "Tags mescladas" : "Tag atualizada");
      setEdit(undefined);
      changed();
    } catch (error) {
      setFeedback(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  return <>
    <div className="group-toolbar">
      <Input type="search" value={term} placeholder={label} aria-label={label} onChange={e => setTerm(e.target.value)} />
      {data && <p className="group-result-count">{count(visible.length)} {manage
        ? (visible.length === 1 ? "tag" : "tags") : (visible.length === 1 ? "álbum" : "álbuns")}</p>}
      {manage && <form className="group-create" onSubmit={e => { e.preventDefault(); void create(); }}>
        <Input aria-label="Nome da nova tag" placeholder="Nome da nova tag" value={newTag} onChange={e => setNewTag(e.target.value)} required />
        <Button type="submit" disabled={creating || !newTag.trim()}>Criar tag</Button>
      </form>}
    </div>
    {!data ? <QueryStatus error={error} retry={refresh} /> : visible.length ? (
      <div className="group-grid">
        {visible.map(tag => <article className="group-card" key={tag.id}>
          <button type="button" className="group-open" aria-label={"Abrir álbum " + tag.name} onClick={() => onAlbum(tag.name)}>
            <GroupPreview tag={tag} key={tag.name + ":" + tag.count} />
            <div className="group-label"><div>
              <h2>{tag.name}</h2><p>{count(tag.count)} {tag.count === 1 ? "foto" : "fotos"}</p>
            </div><span aria-hidden="true">↗</span></div>
          </button>
          {manage && <div className="group-actions">
            <Button variant="outline" aria-label={"Editar ou mesclar " + tag.name} onClick={() => {
              setName(tag.name); setFeedback(""); setEdit({ tag, action: "edit" });
            }}>Editar / mesclar</Button>
            <Button variant="destructive" aria-label={"Apagar tag " + tag.name} onClick={() => {
              setFeedback(""); setEdit({ tag, action: "delete" });
            }}>Apagar</Button>
          </div>}
        </article>)}
      </div>
    ) : <Empty title={manage ? "Nenhuma tag encontrada" : "Nenhum álbum encontrado"} />}
    <Dialog open={Boolean(edit)} onOpenChange={open => { if (!open && !busy) setEdit(undefined); }}>
      {edit && <DialogContent>
        <DialogTitle>{edit.action === "delete" ? "Apagar tag" : "Editar ou mesclar tag"}</DialogTitle>
        <DialogDescription>{edit.action === "delete" ? `Remover “${edit.tag.name}” do catálogo e das fotos associadas?`
          : "Use o nome de uma tag existente para mesclar as duas."}</DialogDescription>
        <form className="dialog-form" onSubmit={event => { event.preventDefault(); void save(); }}>
          {edit.action === "edit" && <>
            <label htmlFor="tag-name">Nome da tag</label>
            <Input id="tag-name" value={name} onChange={e => setName(e.target.value)} required />
            {existing && <p>As fotos serão associadas a “{existing.name}”.</p>}
          </>}
          {feedback && <p className="viewer-feedback" role="alert">{feedback}</p>}
          <div className="dialog-actions">
            <DialogClose asChild><Button variant="outline" disabled={busy}>Cancelar</Button></DialogClose>
            <Button type="submit" variant={edit.action === "delete" ? "destructive" : "default"}
              disabled={busy || (edit.action === "edit" && (!name.trim() || name.trim() === edit.tag.name))}>
              {edit.action === "delete" ? "Apagar tag" : existing ? "Mesclar tags" : "Salvar"}
            </Button>
          </div>
        </form>
      </DialogContent>}
    </Dialog>
  </>;
}
