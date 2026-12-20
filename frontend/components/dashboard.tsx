"use client";

import { Fragment, useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { Button } from "@/components/ui/button";
import { History } from "@/components/history";
import { Gallery, Quarantine } from "@/components/screens/gallery";
import { Groups } from "@/components/screens/groups";
import { Libraries } from "@/components/screens/libraries";
import { Duplicates, Suggestions } from "@/components/screens/review";
import { QueryStatus } from "@/components/common";
import { count, type Stats } from "@/lib/api";
import { useQuery } from "@/lib/query";

const Viewer = dynamic(() => import("@/components/viewer").then(module => module.Viewer), { ssr: false });

const navigation = {
  gallery: ["▦", "Galeria"],
  albums: ["▤", "Álbuns"],
  tags: ["#", "Tags"],
  duplicates: ["◫", "Semelhantes"],
  suggestions: ["✦", "Sugestões"],
  libraries: ["▱", "Bibliotecas"],
  quarantine: ["◇", "Quarentena"],
  history: ["◷", "Histórico"],
} as const;

const metrics = [
  ["photos", "Fotografias", "gallery"],
  ["tags", "Tags", "tags"],
  ["untagged", "Sem tags", "untagged"],
  ["quarantine", "Em quarentena", "quarantine"],
] as const;

type View = keyof typeof navigation;
type Location = { view: View; tag?: string; untagged?: boolean; visit: number };

export function Dashboard() {
  const [location, setLocation] = useState<Location>({ view: "gallery", visit: 0 });
  const [revision, setRevision] = useState(0);
  const [liveStats, setLiveStats] = useState<Stats>();
  const [message, setMessage] = useState<{ text: string; error: boolean }>();
  const [photo, setPhoto] = useState<number>();
  const trigger = useRef<HTMLElement | null>(null);

  const totals = useQuery<Stats>("/stats", revision);
  const stats = liveStats ?? totals.data;
  const { view } = location;
  const title = view === "duplicates" ? "Fotografias semelhantes" : navigation[view][1];

  useEffect(() => {
    if (!message) return;
    const timer = setTimeout(() => setMessage(undefined), 7000);
    return () => clearTimeout(timer);
  }, [message]);

  function notify(text: string, error = false) {
    setMessage({ text, error });
  }
  function open(id: number) {
    trigger.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setPhoto(id);
  }
  function navigate(destination: View | "untagged", tag?: string) {
    setLocation(previous => ({
      view: destination === "untagged" ? "gallery" : destination,
      untagged: destination === "untagged",
      tag,
      visit: previous.visit + 1,
    }));
  }
  function changed() {
    setLiveStats(undefined);
    setRevision(value => value + 1);
  }

  const screenProps = { revision, notify, open, changed };
  const screen = {
    gallery: <Gallery {...screenProps} initialTag={location.tag} initialUntagged={location.untagged} />,
    albums: <Groups {...screenProps} manage={false} onAlbum={name => navigate("gallery", name)} />,
    tags: <Groups {...screenProps} manage onAlbum={name => navigate("gallery", name)} />,
    duplicates: <Duplicates {...screenProps} />,
    suggestions: <Suggestions {...screenProps} />,
    libraries: <Libraries revision={revision} notify={notify} onStats={setLiveStats} />,
    quarantine: <Quarantine {...screenProps} />,
    history: <History key={revision} />,
  }[view];

  return <div className="layout" data-view={view}>
    <aside className="sidebar">
      <div className="brand"><span className="logo" aria-hidden="true">PL</span><span>Photo Library</span></div>
      <nav className="navigation" aria-label="Navegação principal">
        {(Object.keys(navigation) as View[]).map(item => (
          <Fragment key={item}>
            {item === "libraries" && <div className="nav-divider" />}
            <Button variant="ghost" aria-current={item === view ? "page" : undefined} onClick={() => navigate(item)}>
              <span aria-hidden="true">{navigation[item][0]}</span>{navigation[item][1]}
            </Button>
          </Fragment>
        ))}
      </nav>
      <div className="local"><span aria-hidden="true" />Biblioteca local</div>
    </aside>
    <main>
      <header className="page-header">
        <div><p className="breadcrumb">Acervo / {title}</p><h1>{title}</h1></div>
        <Button variant="outline" onClick={changed}>↻ Atualizar</Button>
      </header>
      {message && <div className={message.error ? "notice error" : "notice"} role={message.error ? "alert" : "status"}>{message.text}</div>}
      {stats && <section className="stats" aria-label="Resumo da biblioteca">
        {metrics.map(([metric, label, destination]) =>
          <Button variant="ghost" className="stat" key={metric} onClick={() => navigate(destination)}>
            <span>{label}</span><strong>{count(stats[metric])}</strong>
          </Button>)}
      </section>}
      {!stats && totals.error && <QueryStatus error={totals.error} retry={totals.refresh} />}
      {stats && !stats.exiftool && ["gallery", "tags", "suggestions"].includes(view) &&
        <p className="warning">O ExifTool não está disponível. Novas tags serão gravadas em arquivos XMP auxiliares.</p>}
      <section className="screen" key={location.visit}>{screen}</section>
    </main>
    {photo !== undefined && <Viewer key={photo} id={photo} notify={notify} changed={changed} onClose={() => setPhoto(undefined)}
      restoreFocus={event => {
        if (trigger.current?.isConnected) {
          event.preventDefault();
          trigger.current.focus();
        }
      }} />}
  </div>;
}
