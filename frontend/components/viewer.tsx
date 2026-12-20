"use client";

import Panzoom from "@panzoom/panzoom";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle, Input } from "@/components/ui/primitives";
import { ActionButton, PhotoData, QueryStatus, type Notify } from "@/components/common";
import { errorMessage, photoURL, send, type Photo } from "@/lib/api";
import { useQuery } from "@/lib/query";
import { cn } from "@/lib/utils";

type Dimensions = { width: number; height: number };
const FIT_SCALE = 1;

function ViewerImage({ photo }: { photo: Photo }) {
  const stage = useRef<HTMLDivElement>(null);
  const layer = useRef<HTMLDivElement>(null);
  const zoom = useRef<ReturnType<typeof Panzoom> | null>(null);
  const [source, setSource] = useState<"preview" | "thumb" | "unavailable">("preview");
  const [size, setSize] = useState<Dimensions>();
  const [frame, setFrame] = useState<Dimensions>({ width: 0, height: 0 });
  const [angle, setAngle] = useState(0);
  const [scale, setScale] = useState(1);

  useLayoutEffect(() => {
    const element = stage.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      setFrame(prev => prev.width === width && prev.height === height ? prev : { width, height });
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const element = layer.current;
    const container = stage.current;
    if (!element || !container || !size) return;
    const api = Panzoom(element, {
      startScale: FIT_SCALE,
      minScale: FIT_SCALE,
      maxScale: 6,
      panOnlyWhenZoomed: true,
      cursor: "inherit",
      setTransform(target, { x, y, scale }) {
        // Wheel and pinch zoom can carry a previous pan offset down to fit.
        target.style.transform = scale <= FIT_SCALE ? "none" : `scale(${scale}) translate(${x}px, ${y}px)`;
      },
    });
    zoom.current = api;
    const updateScale = () => {
      const current = api.getScale();
      const { x, y } = api.getPan();
      if (current <= FIT_SCALE && (x !== 0 || y !== 0)) {
        api.reset({ animate: false, silent: true });
      }
      setScale(current);
    };
    element.addEventListener("panzoomchange", updateScale);
    container.addEventListener("wheel", api.zoomWithWheel, { passive: false });
    return () => {
      container.removeEventListener("wheel", api.zoomWithWheel);
      element.removeEventListener("panzoomchange", updateScale);
      api.destroy();
      api.resetStyle();
      zoom.current = null;
    };
  }, [size]);

  useLayoutEffect(() => { zoom.current?.reset({ animate: false }); }, [angle, frame]);

  const sideways = angle % 180 !== 0;
  const fit = size ? Math.max(0, Math.min(1, (frame.width - 24) / (sideways ? size.height : size.width),
    (frame.height - 24) / (sideways ? size.width : size.height))) : 0;
  const width = (size?.width ?? 0) * fit, height = (size?.height ?? 0) * fit;

  return <section className="viewer-main">
    <div className={cn("viewer-stage", scale > 1 && "is-zoomed")} ref={stage} role="region"
      tabIndex={0} aria-label="Imagem. Use mais e menos para ajustar o zoom."
      onKeyDown={event => {
        if (event.ctrlKey || event.metaKey || event.altKey || !zoom.current) return;
        if (event.key === "+" || event.key === "=") zoom.current.zoomIn();
        else if (event.key === "-") zoom.current.zoomOut();
        else if (event.key === "0") zoom.current.reset();
        else return;
        event.preventDefault();
      }}>
      <div ref={layer} className="viewer-layer" style={{ width: sideways ? height : width, height: sideways ? width : height }}>
        {source !== "unavailable" && <img src={photoURL(photo.id, source)} alt={photo.name} draggable={false}
          style={{ width, height, rotate: angle + "deg" }}
          onLoad={event => {
            setSize({ width: event.currentTarget.naturalWidth, height: event.currentTarget.naturalHeight });
            setScale(1);
          }}
          onError={() => {
            setSize(undefined);
            setScale(1);
            setSource(source === "preview" ? "thumb" : "unavailable");
          }} />}
      </div>
      {source !== "preview" && <span className="preview-unavailable" role="status">
        {source === "thumb" ? "Mostrando a miniatura. Prévia do original indisponível." : "Prévia e miniatura indisponíveis."}
      </span>}
    </div>
    <div className="viewer-tools" role="group" aria-label="Controles da imagem">
      <Button variant="outline" aria-label="Diminuir zoom" disabled={!size || scale <= 1} onClick={() => zoom.current?.zoomOut()}>−</Button>
      <output aria-label="Zoom">{Math.round(scale * 100)}%</output>
      <Button variant="outline" aria-label="Aumentar zoom" disabled={!size || scale >= 6} onClick={() => zoom.current?.zoomIn()}>+</Button>
      <Button variant="outline" disabled={!size} onClick={() => zoom.current?.reset()}>Ajustar</Button>
      <Button variant="outline" disabled={!size} aria-label="Girar 90° à esquerda" onClick={() => setAngle(value => (value - 90) % 360)}>↶</Button>
      <Button variant="outline" disabled={!size} aria-label="Girar 90° à direita" onClick={() => setAngle(value => (value + 90) % 360)}>↷</Button>
    </div>
  </section>;
}

export function Viewer({ id, onClose, restoreFocus, notify, changed }: {
  id: number; onClose: () => void; restoreFocus: (event: Event) => void; notify: Notify; changed: () => void;
}) {
  const [expanded, setExpanded] = useState(() => window.matchMedia("(min-width: 761px)").matches);
  const [tag, setTag] = useState("");
  const [feedback, setFeedback] = useState("");
  const [adding, setAdding] = useState(false);
  const { data: photo, error, refresh } = useQuery<Photo>("/photos/" + id);

  function report(message: string, failed?: boolean) {
    if (failed) setFeedback(message);
    else notify(message);
  }
  async function updateTag(operation: { add?: string[]; remove?: string[] }) {
    setFeedback("");
    await send("/photos/" + id + "/tags", "PUT", operation);
    setTag("");
    refresh();
    changed();
  }

  return <Dialog open onOpenChange={open => { if (!open) onClose(); }}>
    <DialogContent className="viewer-dialog" onCloseAutoFocus={restoreFocus} onPointerDownOutside={event => event.preventDefault()}>
      <header className="viewer-header">
        <DialogTitle title={photo?.name}>{photo?.name ?? "Fotografia"}</DialogTitle>
        <DialogDescription className="sr-only">Visualizador da fotografia</DialogDescription>
        <Button variant="outline" aria-expanded={expanded} aria-controls="viewer-info" onClick={() => setExpanded(value => !value)}>Detalhes</Button>
        <DialogClose asChild><Button variant="outline">Fechar</Button></DialogClose>
      </header>
      {!photo ? <div className="viewer-loading"><QueryStatus error={error} retry={refresh} /></div> : <div className="viewer-body">
        <ViewerImage photo={photo} />
        <section className="viewer-info" id="viewer-info" hidden={!expanded}>
          <h3>Arquivo</h3><PhotoData photo={photo} storage /><code className="preview-path">{photo.path}</code>
          {feedback && <p role="alert" className="viewer-feedback">{feedback}</p>}
          {photo.status === "active" && <>
            <h3>Tags</h3>
            <form className="viewer-tag-form" onSubmit={async event => {
              event.preventDefault();
              if (!tag.trim() || adding) return;
              setAdding(true);
              try { await updateTag({ add: [tag.trim()] }); }
              catch (error) { setFeedback(errorMessage(error)); }
              finally { setAdding(false); }
            }}>
              <Input value={tag} onChange={e => setTag(e.target.value)} placeholder="Nova tag" aria-label="Nova tag" />
              <Button type="submit" disabled={adding || !tag.trim()}>Adicionar tag</Button>
            </form>
            {photo.tags.length > 0 && <div className="chips">
              {photo.tags.map(name => <ActionButton key={name} variant="ghost" className="chip" notify={report}
                aria-label={"Remover tag " + name} action={() => updateTag({ remove: [name] })}>{name} ×</ActionButton>)}
            </div>}
            <ActionButton variant="destructive" className="viewer-quarantine" notify={report} action={async () => {
              if (!window.confirm("Mover a foto original e seu sidecar para a quarentena?")) return;
              await send("/photos/" + id + "/quarantine", "POST", { confirm: true });
              changed();
              onClose();
              notify("Foto em quarentena");
            }}>Mover para quarentena</ActionButton>
          </>}
          {photo.status === "quarantined" && <ActionButton className="viewer-quarantine" notify={report} action={async () => {
            await send("/photos/" + id + "/restore", "POST", {});
            changed();
            onClose();
            notify("Foto restaurada");
          }}>Restaurar</ActionButton>}
        </section>
      </div>}
    </DialogContent>
  </Dialog>;
}
