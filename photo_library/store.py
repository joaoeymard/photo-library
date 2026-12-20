from __future__ import annotations

import json
import os
import shutil
import sqlite3
import tempfile
import time
import uuid
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from pathlib import Path

from . import imaging, metadata

BASE = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("PHOTO_LIBRARY_DATA", BASE / "data")).expanduser().resolve()
SCHEMA = """
CREATE TABLE IF NOT EXISTS libraries(id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS photos(
 id INTEGER PRIMARY KEY, library_id INTEGER NOT NULL REFERENCES libraries(id),
 path TEXT UNIQUE NOT NULL, sha TEXT NOT NULL, phash TEXT NOT NULL,
 size INTEGER NOT NULL, mtime INTEGER NOT NULL, side_mtime INTEGER NOT NULL DEFAULT 0,
 width INTEGER NOT NULL, height INTEGER NOT NULL, captured TEXT NOT NULL,
 sharpness REAL NOT NULL, brightness REAL NOT NULL, thumb TEXT NOT NULL,
 storage TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active', quarantine TEXT
);
CREATE INDEX IF NOT EXISTS photo_sha ON photos(sha);
CREATE INDEX IF NOT EXISTS photo_library ON photos(library_id,status);
CREATE TABLE IF NOT EXISTS tags(id INTEGER PRIMARY KEY, name TEXT NOT NULL, key TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS photo_tags(photo_id INTEGER REFERENCES photos(id) ON DELETE CASCADE,
 tag_id INTEGER REFERENCES tags(id) ON DELETE CASCADE, PRIMARY KEY(photo_id,tag_id));
CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY, at TEXT DEFAULT CURRENT_TIMESTAMP, action TEXT NOT NULL, details TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS suggestions(photo_id INTEGER REFERENCES photos(id) ON DELETE CASCADE,
 name TEXT NOT NULL, confidence REAL, source TEXT NOT NULL, PRIMARY KEY(photo_id,name,source));
"""

class Library:
    def __init__(self, directory=DATA):
        self.data = Path(directory).resolve()
        self.cache = self.data / "thumbnails"
        self.cache.mkdir(parents=True, exist_ok=True)
        self.db = self.data / "library.db"
        with self.connect() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def connect(self, write=False):
        c = sqlite3.connect(self.db, timeout=60)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA busy_timeout=60000")
        try:
            if write:
                c.execute("BEGIN IMMEDIATE")
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:
            c.close()

    def log(self,c,action,details):
        c.execute("INSERT INTO history(action,details) VALUES(?,?)",(action,json.dumps(details,ensure_ascii=False)))

    def tag_id(self,c,name):
        name = metadata.norm([name])[0]
        c.execute("INSERT OR IGNORE INTO tags(name,key) VALUES(?,?)",(name,name.casefold()))
        return c.execute("SELECT id FROM tags WHERE key=?",(name.casefold(),)).fetchone()[0]

    def associate(self,c,pid,tags):
        c.execute("DELETE FROM photo_tags WHERE photo_id=?",(pid,))
        for name in metadata.norm(tags):
            c.execute("INSERT INTO photo_tags VALUES(?,?)",(pid,self.tag_id(c,name)))

    def tag_names(self,c,pid):
        return [r[0] for r in c.execute("SELECT t.name FROM tags t JOIN photo_tags pt ON pt.tag_id=t.id WHERE pt.photo_id=? ORDER BY t.key",(pid,))]

    def serialize(self,c,r):
        return dict(r) | {"tags":self.tag_names(c,r["id"]), "name":Path(r["path"]).name}

    def libraries(self):
        with self.connect() as c:
            return [dict(r) for r in c.execute("SELECT l.*, (SELECT COUNT(*) FROM photos p WHERE p.library_id=l.id AND p.status='active') count FROM libraries l ORDER BY l.path")]

    def register(self,path):
        root = Path(path).expanduser().resolve(strict=True)
        if not root.is_dir() or root == Path(root.anchor) or root.is_relative_to(self.data):
            raise ValueError("Selecione uma pasta de fotos (não a raiz do disco nem a pasta de dados)")
        with self.connect(True) as c:
            existing = c.execute("SELECT * FROM libraries").fetchall()
            for row in existing:
                other = Path(row["path"])
                if root != other and (root.is_relative_to(other) or other.is_relative_to(root)):
                    raise ValueError("Bibliotecas não podem se sobrepor")
            c.execute("INSERT OR IGNORE INTO libraries(path) VALUES(?)",(str(root),))
            return c.execute("SELECT id FROM libraries WHERE path=?",(str(root),)).fetchone()[0]

    def scan(self,path,progress=None,*,folders=None,discovery=None):
        root = Path(path).expanduser().resolve()
        selected = None
        if folders is not None:
            if not folders or any(not folder for folder in folders):
                raise ValueError("Selecione ao menos uma pasta e preencha todos os caminhos")
            selected = set()
            for folder in folders:
                candidate = root / folder
                resolved = candidate.resolve()
                if (not resolved.is_relative_to(root) or resolved.is_relative_to(self.data)
                        or candidate.is_symlink()):
                    raise ValueError(f"Pasta fora do escopo da biblioteca: {candidate}")
                selected.add(resolved)
        lid = self.register(path)
        changed = skipped = 0
        errors = []
        seen = set()
        walk_errors = []
        files = []
        visited = 0
        if selected is None:
            for directory, dirs, names in os.walk(root, followlinks=False, onerror=lambda e:walk_errors.append(str(e))):
                dirs[:] = [d for d in dirs if not (Path(directory)/d).is_symlink() and not (Path(directory)/d).resolve().is_relative_to(self.data)]
                files.extend(Path(directory)/n for n in names if Path(n).suffix.lower() in imaging.EXTENSIONS and not n.startswith(".photo-library-"))
                if discovery:
                    visited += 1
                    discovery(str(Path(directory).relative_to(root)), visited, len(files))
        else:
            for folder in sorted(selected):
                try:
                    with os.scandir(folder) as entries:
                        files.extend(
                            Path(entry.path) for entry in entries
                            if not entry.name.startswith(("._", ".photo-library-"))
                            and Path(entry.name).suffix.lower() in imaging.EXTENSIONS
                            and entry.is_file(follow_symlinks=False)
                        )
                except OSError as error:
                    walk_errors.append(str(error))
                else:
                    if discovery:
                        visited += 1
                        discovery(str(folder.relative_to(root)), visited, len(files))
        def inspect_file(path, defer_thumbnail):
            info = imaging.inspect(path, self.cache, defer_thumbnail=defer_thumbnail)
            tags, storage = metadata.read_tags(path)
            return info, tags, storage

        def store_file(p, st, xmp, side_mtime, inspection):
            nonlocal changed
            info, tags, storage = inspection
            destination = self.cache / info["thumb"]
            data = info.get("thumbnail_data")
            if data is not None and not destination.exists():
                with tempfile.NamedTemporaryFile(dir=self.cache, delete=False) as temp:
                    temporary = Path(temp.name)
                    try:
                        temp.write(data)
                        temp.close()
                        temporary.chmod(0o644)
                        temporary.replace(destination)
                    finally:
                        temporary.unlink(missing_ok=True)
            vals = [lid,str(p),info["sha"],info["phash"],st.st_size,st.st_mtime_ns,side_mtime,
                    info["width"],info["height"],info["captured"],info["sharpness"],info["brightness"],info["thumb"],storage]
            with self.connect(True) as c:
                latest=p.stat()
                latest_side=xmp.stat().st_mtime_ns if xmp.exists() else 0
                if (latest.st_mtime_ns,latest.st_size,latest_side)!=(st.st_mtime_ns,st.st_size,side_mtime):
                    raise ValueError("Arquivo mudou durante indexação; reexecute")
                current=c.execute("SELECT status FROM photos WHERE path=?",(str(p),)).fetchone()
                if current and current["status"]=="quarantined":
                    raise ValueError("Foto em quarentena")
                c.execute("""INSERT INTO photos(library_id,path,sha,phash,size,mtime,side_mtime,width,height,captured,sharpness,brightness,thumb,storage)
                 VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(path) DO UPDATE SET
                 sha=excluded.sha,phash=excluded.phash,size=excluded.size,mtime=excluded.mtime,side_mtime=excluded.side_mtime,
                 width=excluded.width,height=excluded.height,captured=excluded.captured,sharpness=excluded.sharpness,
                 brightness=excluded.brightness,thumb=excluded.thumb,storage=excluded.storage,status='active'""",vals)
                pid = c.execute("SELECT id FROM photos WHERE path=?",(str(p),)).fetchone()[0]
                self.associate(c,pid,tags)
            changed += 1

        def store_pending(entry):
            p, st, xmp, side_mtime, inspection = entry
            try:
                store_file(p, st, xmp, side_mtime, inspection.result())
            except Exception as e:
                errors.append({"file":str(p),"error":str(e)})

        workers = 6
        pending = deque()
        reader = ThreadPoolExecutor(max_workers=workers) if selected is not None else nullcontext()
        with reader as executor:
            for i,p in enumerate(files):
                if progress:
                    progress(i,len(files),str(p.name))
                try:
                    if p.is_symlink() or not p.resolve().is_relative_to(root):
                        continue
                    seen.add(str(p))
                    with self.connect() as c:
                        old = c.execute("SELECT * FROM photos WHERE path=?",(str(p),)).fetchone()
                    if old and old["status"] == "quarantined":
                        raise ValueError("Caminho reservado por item em quarentena")
                    st = p.stat()
                    xmp = metadata.sidecar(p)
                    side_mtime = xmp.stat().st_mtime_ns if xmp.exists() else 0
                    if old and old["status"]=="active" and (old["mtime"],old["size"],old["side_mtime"]) == (st.st_mtime_ns,st.st_size,side_mtime) and (self.cache / old["thumb"]).exists():
                        skipped += 1
                        continue
                    if executor is None:
                        store_file(p, st, xmp, side_mtime, inspect_file(p, False))
                    else:
                        pending.append((p, st, xmp, side_mtime, executor.submit(inspect_file, p, True)))
                        if len(pending) >= workers * 2:
                            store_pending(pending.popleft())
                except Exception as e:
                    errors.append({"file":str(p),"error":str(e)})
            while pending:
                store_pending(pending.popleft())
        with self.connect(True) as c:
            if not walk_errors:
                for row in c.execute("SELECT id,path FROM photos WHERE library_id=? AND status='active'",(lid,)).fetchall():
                    original = Path(row["path"])
                    if (selected is None or original.parent in selected) and row["path"] not in seen and not original.exists():
                        c.execute("UPDATE photos SET status='missing' WHERE id=?",(row["id"],))
            report = {"library":str(root),"indexed":changed,"unchanged":skipped,"errors":errors,"walk_errors":walk_errors}
            self.log(c,"scan",report)
        if progress:
            progress(len(files),len(files),"Concluído")
        return report

    def stats(self):
        with self.connect() as c:
            return {"photos":c.execute("SELECT COUNT(*) FROM photos WHERE status='active'").fetchone()[0],
                    "tags":c.execute("SELECT COUNT(*) FROM tags").fetchone()[0],
                    "untagged":c.execute("SELECT COUNT(*) FROM photos p WHERE status='active' AND NOT EXISTS(SELECT 1 FROM photo_tags WHERE photo_id=p.id)").fetchone()[0],
                    "quarantine":c.execute("SELECT COUNT(*) FROM photos WHERE status='quarantined'").fetchone()[0],
                    "missing":c.execute("SELECT COUNT(*) FROM photos WHERE status='missing'").fetchone()[0],
                    "suggestions":c.execute("SELECT COUNT(*) FROM suggestions JOIN photos ON photos.id=suggestions.photo_id WHERE status='active'").fetchone()[0],
                    "exiftool":bool(metadata.exiftool())}

    def photos(self,q="",tags=(),status="active",untagged=False,limit=80,offset=0):
        where=["p.status=?"]; args=[status]
        if q:
            where.append("(p.path LIKE ? OR p.captured LIKE ? OR EXISTS(SELECT 1 FROM photo_tags pt JOIN tags t ON t.id=pt.tag_id WHERE pt.photo_id=p.id AND t.key LIKE ?))")
            args.extend(["%"+q+"%","%"+q+"%","%"+q.casefold()+"%"])
        for tag in tags:
            where.append("EXISTS(SELECT 1 FROM photo_tags pt JOIN tags t ON t.id=pt.tag_id WHERE pt.photo_id=p.id AND t.key=?)")
            args.append(tag.casefold())
        if untagged:
            where.append("NOT EXISTS(SELECT 1 FROM photo_tags WHERE photo_id=p.id)")
        cond=" AND ".join(where)
        with self.connect() as c:
            total=c.execute(f"SELECT COUNT(*) FROM photos p WHERE {cond}",args).fetchone()[0]
            rows=c.execute(f"SELECT p.* FROM photos p WHERE {cond} ORDER BY captured DESC,id DESC LIMIT ? OFFSET ?",[*args,min(limit,500),offset]).fetchall()
            return {"total":total,"items":[self.serialize(c,r) for r in rows]}

    def tags(self):
        with self.connect() as c:
            return [dict(r) for r in c.execute("""SELECT t.id,t.name,COUNT(p.id) count,MAX(p.id) cover FROM tags t
                LEFT JOIN photo_tags pt ON pt.tag_id=t.id LEFT JOIN photos p ON p.id=pt.photo_id AND p.status='active'
                GROUP BY t.id ORDER BY t.key""")]

    def create_tag(self,name):
        with self.connect(True) as c:
            tid=self.tag_id(c,name)
            self.log(c,"tag.create",{"id":tid,"name":name})
            return tid

    def get(self,pid):
        with self.connect() as c:
            r=c.execute("SELECT * FROM photos WHERE id=?",(pid,)).fetchone()
            if not r:
                raise ValueError("Foto não encontrada")
            return self.serialize(c,r)

    def safe_path(self,c,row):
        p=Path(row["path"])
        root=Path(c.execute("SELECT path FROM libraries WHERE id=?",(row["library_id"],)).fetchone()[0])
        if not p.resolve().is_relative_to(root) or p.is_symlink() or not p.is_file():
            raise ValueError("Arquivo ausente ou fora da biblioteca")
        if row["status"]!="active":
            raise ValueError("Foto indisponível")
        if imaging.sha256(p)!=row["sha"]:
            raise ValueError("Arquivo alterado externamente; indexe novamente")
        side=metadata.sidecar(p)
        if (side.stat().st_mtime_ns if side.exists() else 0) != row["side_mtime"]:
            raise ValueError("Sidecar alterado; indexe novamente")
        return p

    def update_tags(self,pid,add=(),remove=(),replace=None):
        with self.connect(True) as c:
            row=c.execute("SELECT * FROM photos WHERE id=?",(pid,)).fetchone()
            if not row:
                raise ValueError("Foto não encontrada")
            before=self.tag_names(c,pid)
            desired=metadata.norm(replace if replace is not None else [t for t in before if t.casefold() not in {x.casefold() for x in remove}] + list(add))
            # Use canonical spelling when a case-insensitive tag already exists.
            desired=[c.execute("SELECT name FROM tags WHERE key=?",(t.casefold(),)).fetchone()[0] if c.execute("SELECT 1 FROM tags WHERE key=?",(t.casefold(),)).fetchone() else t for t in desired]
            if desired == before:
                return {"id":pid,"tags":before,"storage":row["storage"],"changed":False}
            p=self.safe_path(c,row)
            backup=self.data/"metadata-backups"/uuid.uuid4().hex
            mode=metadata.write_tags(p,desired,backup)
            xmp=metadata.sidecar(p)
            st=p.stat()
            digest=imaging.sha256(p)
            thumb=row["thumb"]
            c.execute("UPDATE photos SET sha=?,size=?,mtime=?,side_mtime=?,storage=? WHERE id=?",
                      (digest,st.st_size,st.st_mtime_ns,xmp.stat().st_mtime_ns if xmp.exists() else 0,mode,pid))
            self.associate(c,pid,desired)
            self.log(c,"tags.update",{"id":pid,"before":before,"after":desired,"backup":str(backup),"mode":mode})
            return {"id":pid,"tags":desired,"storage":mode,"changed":True}

    def change_tag(self,tid,new=None):
        with self.connect() as c:
            row=c.execute("SELECT * FROM tags WHERE id=?",(tid,)).fetchone()
            if not row:
                raise ValueError("Tag não encontrada")
            name=row["name"]
            rows=c.execute("SELECT p.id,p.status FROM photos p JOIN photo_tags pt ON pt.photo_id=p.id WHERE pt.tag_id=?",(tid,)).fetchall()
            if any(r["status"]!="active" for r in rows):
                raise ValueError("Há fotos ausentes ou em quarentena com essa tag; restaure/reindexe primeiro")
        if new is not None:
            new=metadata.norm([new])[0]
            if new.casefold()==name.casefold():
                if new==name:
                    return {"changed":0}
                raise ValueError("Para alterar apenas maiúsculas, use um nome intermediário")
            self.create_tag(new)
        count=0
        for r in rows:
            self.update_tags(r["id"],add=[new] if new else [],remove=[name])
            count+=1
        with self.connect(True) as c:
            # Do not drop associations added by another process during the bulk operation.
            if c.execute("SELECT 1 FROM photo_tags WHERE tag_id=?",(tid,)).fetchone():
                raise ValueError("Tag ainda em uso; repita a operação")
            c.execute("DELETE FROM tags WHERE id=?",(tid,))
            self.log(c,"tag.rename" if new else "tag.delete",{"old":name,"new":new,"count":count})
        return {"changed":count}

    def history(self, *, summary=False):
        with self.connect() as c:
            if summary:
                return [dict(row) for row in c.execute(
                    "SELECT id, at, action FROM history ORDER BY id DESC LIMIT 200"
                )]
            return [dict(r) | {"details":json.loads(r["details"])} for r in c.execute("SELECT * FROM history ORDER BY id DESC LIMIT 200")]

    def history_record(self, entry_id):
        with self.connect() as c:
            row = c.execute("SELECT details FROM history WHERE id=?", (entry_id,)).fetchone()
            return row["details"] if row is not None else None

    def duplicates(self,threshold=98,limit=100):
        if not 90<=threshold<=100 or not 1<=limit<=500:
            raise ValueError("Similaridade entre 90 e 100; limite entre 1 e 500")
        import math
        with self.connect() as c:
            rows=c.execute("SELECT * FROM photos WHERE status='active' ORDER BY id").fetchall()
            exact=defaultdict(list)
            for r in rows:
                exact[r["sha"]].append(r)
            def best(rs):
                # A heuristic, not a decision to delete: detail and pixel count.
                return max(rs,key=lambda r:(r["width"]*r["height"],r["sharpness"],r["size"],-r["id"]))
            def group(kind,rs,score):
                ref=best(rs)
                return {"kind":kind,"similarity":round(score,3),"recommended":ref["id"],
                        "photos":[self.serialize(c,r) for r in sorted(rs,key=lambda r:(r["id"]!=ref["id"],r["id"]))]}
            result=[]
            for rs in exact.values():
                if len(rs)>1:
                    result.append(group("exact",rs,100))
            total_exact=len(result)
            if len(result)>=limit:
                return {"groups":result[:limit],"truncated":True,"compared":0,"exact_groups":total_exact}
            # Multi-index Hamming search. A match within d bits must share at least
            # one of d+1 disjoint bit blocks, so no candidates are missed by bucketing.
            d=math.floor((100-threshold)*imaging.BITS/100 + 1e-9)
            blocks=d+1
            splits=[(i*imaging.BITS//blocks,(i+1)*imaging.BITS//blocks) for i in range(blocks)]
            buckets=defaultdict(list)
            comparisons=0
            for r in (best(rs) for rs in exact.values()):
                value=int(r["phash"],16)
                keys=[(i,(value>>a)&((1<<(b-a))-1)) for i,(a,b) in enumerate(splits)]
                candidates={p["id"]:p for key in keys for p in buckets[key]}
                for p in candidates.values():
                    comparisons+=1
                    if comparisons>2_000_000:
                        return {"groups":result,"truncated":True,"compared":comparisons,"exact_groups":total_exact}
                    score=imaging.similarity(r["phash"],p["phash"])
                    if score>=threshold:
                        result.append(group("visual",[r,p],score))
                        if len(result)>=limit:
                            return {"groups":result,"truncated":True,"compared":comparisons,"exact_groups":total_exact}
                for key in keys:
                    buckets[key].append(r)
            result.sort(key=lambda g:(g["kind"]!="exact",-g["similarity"]))
            return {"groups":result,"truncated":False,"compared":comparisons,"exact_groups":total_exact}

    @staticmethod
    def copy_exclusive(src,dst):
        """Copy and verify; never overwrite a destination."""
        with src.open("rb") as inp, dst.open("xb") as out:
            shutil.copyfileobj(inp,out,1024*1024)
            out.flush()
            os.fsync(out.fileno())
        shutil.copystat(src,dst)
        if imaging.sha256(src)!=imaging.sha256(dst):
            raise ValueError("Falha de verificação; origem preservada")

    def quarantine(self,pid):
        with self.connect(True) as c:
            row=c.execute("SELECT * FROM photos WHERE id=?",(pid,)).fetchone()
            if not row:
                raise ValueError("Foto não encontrada")
            p=self.safe_path(c,row)
            xmp=metadata.sidecar(p)
            if xmp.is_symlink():
                raise ValueError("Sidecar simbólico recusado")
            folder=self.data/"quarantine"/uuid.uuid4().hex
            folder.mkdir(parents=True)
            dst=folder/p.name
            manifest=folder/"manifest.json"
            manifest.write_text(json.dumps({"id":pid,"original":str(p),"sha":row["sha"],"sidecar":xmp.exists()},ensure_ascii=False),encoding="utf-8")
            self.copy_exclusive(p,dst)
            if xmp.exists():
                self.copy_exclusive(xmp,metadata.sidecar(dst))
            if imaging.sha256(p)!=row["sha"]:
                raise ValueError("Origem mudou durante cópia; nenhuma remoção feita")
            # Both files have verified copies before removing originals.
            try:
                if xmp.exists():
                    xmp.unlink()
                p.unlink()
            except OSError:
                if not xmp.exists() and metadata.sidecar(dst).exists():
                    self.copy_exclusive(metadata.sidecar(dst),xmp)
                raise
            c.execute("UPDATE photos SET status='quarantined',quarantine=? WHERE id=?",(str(dst),pid))
            self.log(c,"quarantine",{"id":pid,"original":str(p),"copy":str(dst)})
            return {"id":pid,"status":"quarantined"}

    def restore(self,pid):
        with self.connect(True) as c:
            r=c.execute("SELECT * FROM photos WHERE id=? AND status='quarantined'",(pid,)).fetchone()
            if not r:
                raise ValueError("Foto não está em quarentena")
            src=Path(r["quarantine"]); dst=Path(r["path"])
            root=Path(c.execute("SELECT path FROM libraries WHERE id=?",(r["library_id"],)).fetchone()[0])
            if not src.resolve().is_relative_to(self.data/"quarantine") or src.is_symlink() or imaging.sha256(src)!=r["sha"]:
                raise ValueError("Cópia inválida")
            if not dst.resolve().is_relative_to(root) or not dst.parent.is_dir() or dst.exists() or dst.is_symlink() or metadata.sidecar(dst).exists() or metadata.sidecar(dst).is_symlink():
                raise ValueError("Destino indisponível; restauração não sobrescreve arquivos")
            self.copy_exclusive(src,dst)
            if metadata.sidecar(src).exists():
                self.copy_exclusive(metadata.sidecar(src),metadata.sidecar(dst))
            st=dst.stat()
            c.execute("UPDATE photos SET status='active',quarantine=NULL,mtime=?,side_mtime=? WHERE id=?",
                      (st.st_mtime_ns,metadata.sidecar(dst).stat().st_mtime_ns if metadata.sidecar(dst).exists() else 0,pid))
            self.log(c,"restore",{"id":pid,"path":str(dst),"retained_backup":str(src)})
            # Retain the verified quarantine copy for manual recovery, even if DB commit fails.
            return {"id":pid,"status":"active"}

    def suggest_context(self):
        count=0
        with self.connect(True) as c:
            for row in c.execute("SELECT p.*,l.path root FROM photos p JOIN libraries l ON l.id=p.library_id WHERE p.status='active'").fetchall():
                relative=Path(row["path"]).relative_to(row["root"])
                ideas=[(part,0.75,"folder") for part in relative.parts[:-1] if part.strip() and len(part)<=120 and not part.startswith(".")]
                if len(row["captured"])>=4 and row["captured"][:4].isdigit():
                    ideas.append((row["captured"][:4],1.0,"exif-year"))
                existing={t.casefold() for t in self.tag_names(c,row["id"])}
                for name,score,source in ideas:
                    try:
                        name=metadata.norm([name])[0]
                    except ValueError:
                        continue
                    if name.casefold() not in existing:
                        count+=c.execute("INSERT OR IGNORE INTO suggestions VALUES(?,?,?,?)",(row["id"],name,score,source)).rowcount
            self.log(c,"suggest.context",{"created":count})
        return {"created":count}

    def suggestions(self,limit=100):
        with self.connect() as c:
            return [dict(r) for r in c.execute("""SELECT s.*,p.path FROM suggestions s JOIN photos p ON p.id=s.photo_id
                WHERE p.status='active' ORDER BY s.confidence DESC,s.photo_id LIMIT ?""",(limit,))]

    def resolve_suggestion(self,pid,name,source,accept):
        with self.connect() as c:
            if not c.execute("SELECT 1 FROM suggestions WHERE photo_id=? AND name=? AND source=?",(pid,name,source)).fetchone():
                raise ValueError("Sugestão não existe")
        if accept:
            self.update_tags(pid,add=[name])
        with self.connect(True) as c:
            c.execute("DELETE FROM suggestions WHERE photo_id=? AND name=? AND source=?",(pid,name,source))
        return {"accepted":accept}
