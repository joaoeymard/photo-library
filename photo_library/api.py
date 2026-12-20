from __future__ import annotations
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import re
from threading import Lock, Thread
from uuid import uuid4
from fastapi import FastAPI, HTTPException, Request, Query
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .store import Library

WEB=Path(__file__).resolve().parent/"web"
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
       "frame-ancestors 'none'; object-src 'none'; base-uri 'none'")


def frontend_export():
    for directory in (WEB.parent / "frontend_export", WEB.parent.parent / "frontend" / "out"):
        if (directory / "index.html").is_file() and (directory / "_next").is_dir():
            return directory
    return None


def frontend_policy(index: bytes):
    # Next's static export embeds its bootstrap data in inline script tags.
    # Allow only the exact scripts produced by the build.
    scripts = re.findall(rb"<script(?:\s[^>]*)?>(.*?)</script>", index, flags=re.DOTALL)
    hashes = dict.fromkeys(b64encode(sha256(script).digest()).decode() for script in scripts if script)
    sources = "".join(f" 'sha256-{digest}'" for digest in hashes)
    return CSP.replace("script-src 'self'", "script-src 'self'" + sources)

class Scan(BaseModel):
    path:str
class Tag(BaseModel):
    name:str
class TagEdit(BaseModel):
    add:list[str]=Field(default_factory=list)
    remove:list[str]=Field(default_factory=list)
    replace:list[str]|None=None
class Confirm(BaseModel):
    confirm:bool=False
class Suggestion(BaseModel):
    photo_id:int
    name:str
    source:str
    accept:bool

def create_app(library=None):
    lib=library or Library()
    app=FastAPI(title="Photo Library",docs_url=None,redoc_url=None)
    frontend = frontend_export()
    index_page = (frontend / "index.html").read_bytes() if frontend else None
    index_policy = frontend_policy(index_page) if index_page is not None else CSP
    jobs={}
    lock=Lock()

    @app.middleware("http")
    async def local_only(request:Request,call_next):
        # Local-only app: prevent cross-origin writes and DNS-rebinding requests.
        host=request.headers.get("host","").split(":")[0]
        if host not in {"localhost","127.0.0.1","testserver"}:
            return JSONResponse({"detail":"Acesso apenas local"},status_code=403)
        origin=request.headers.get("origin")
        if origin and origin not in {f"http://{request.headers.get('host')}",f"https://{request.headers.get('host')}"}:
            return JSONResponse({"detail":"Origem não autorizada"},status_code=403)
        response=await call_next(request)
        response.headers["Cache-Control"]="no-store"
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers.setdefault("Content-Security-Policy", CSP)
        return response

    @app.exception_handler(ValueError)
    @app.exception_handler(OSError)
    async def error(request,exc):
        return JSONResponse({"detail":str(exc)},status_code=400)

    @app.get("/api/stats")
    def stats(): return lib.stats()
    @app.get("/api/libraries")
    def libraries(): return lib.libraries()
    @app.post("/api/scan",status_code=202)
    def scan(body:Scan):
        with lock:
            if any(j["status"]=="running" for j in jobs.values()):
                raise HTTPException(409,"Já há uma indexação em execução")
            jid=uuid4().hex
            jobs[jid]={"id":jid,"status":"running","phase":"discovery","done":0,"total":0,
                       "current":"","path":body.path,"folders_seen":0,"files_found":0,"recent_folders":[]}
        def discovery(folder, folder_count, file_count):
            with lock:
                job = jobs[jid]
                job.update(folders_seen=folder_count, files_found=file_count,
                           recent_folders=[folder, *job["recent_folders"][:4]])
        def progress(done,total,current):
            with lock:
                jobs[jid].update(phase="indexing",done=done,total=total,current=current)
        def run():
            try:
                result=lib.scan(body.path,progress,discovery=discovery)
                with lock: jobs[jid].update(status="done",result=result)
            except Exception as e:
                with lock: jobs[jid].update(status="failed",error=str(e))
        Thread(target=run,daemon=True).start()
        return {"id":jid}
    @app.get("/api/jobs")
    def list_jobs():
        with lock: return [job.copy() for job in list(jobs.values())[-30:][::-1]]
    @app.get("/api/photos")
    def photos(q:str="",tag:list[str]=Query(default=[]),status:str="active",untagged:bool=False,limit:int=Query(80,ge=1,le=500),offset:int=Query(0,ge=0)):
        return lib.photos(q,tag,status,untagged,limit,offset)
    @app.get("/api/photos/{pid}")
    def photo(pid:int): return lib.get(pid)
    @app.get("/api/photos/{pid}/thumb")
    def thumbnail(pid:int):
        p=lib.get(pid)
        path=lib.cache/p["thumb"]
        if not path.is_file(): raise HTTPException(404,"Miniatura ausente")
        return FileResponse(path,media_type="image/jpeg")
    @app.get("/api/photos/{pid}/preview")
    def preview(pid:int):
        from io import BytesIO
        from PIL import Image, ImageOps
        with lib.connect() as c:
            p=c.execute("SELECT * FROM photos WHERE id=?",(pid,)).fetchone()
            if not p or p["status"] not in {"active","quarantined"}:
                raise HTTPException(404,"Foto indisponível")
            if p["status"]=="active":
                path=lib.safe_path(c,p)
            else:
                path=Path(p["quarantine"])
                if not path.resolve().is_relative_to(lib.data/"quarantine") or path.is_symlink():
                    raise HTTPException(403,"Caminho inválido")
            with Image.open(path) as im:
                img=ImageOps.exif_transpose(im).convert("RGB")
                img.thumbnail((2560,2560))
                out=BytesIO()
                img.save(out,"JPEG",quality=94)
        return Response(out.getvalue(),media_type="image/jpeg")
    @app.get("/api/tags")
    def tags(): return lib.tags()
    @app.post("/api/tags")
    def create(body:Tag): return {"id":lib.create_tag(body.name)}
    @app.put("/api/tags/{tid}")
    def rename(tid:int,body:Tag): return lib.change_tag(tid,body.name)
    @app.delete("/api/tags/{tid}")
    def delete(tid:int,confirm:bool=False):
        if not confirm: raise HTTPException(400,"Confirme a remoção")
        return lib.change_tag(tid)
    @app.put("/api/photos/{pid}/tags")
    def update(pid:int,body:TagEdit): return lib.update_tags(pid,body.add,body.remove,body.replace)
    @app.get("/api/duplicates")
    def duplicates(threshold:float=Query(98,ge=90,le=100),limit:int=Query(100,ge=1,le=500)): return lib.duplicates(threshold,limit)
    @app.post("/api/photos/{pid}/quarantine")
    def quarantine(pid:int,body:Confirm):
        if not body.confirm: raise HTTPException(400,"Confirmação obrigatória")
        return lib.quarantine(pid)
    @app.post("/api/photos/{pid}/restore")
    def restore(pid:int): return lib.restore(pid)
    @app.get("/api/history")
    def history(summary: bool = False):
        return lib.history(summary=summary)

    @app.get("/api/history/{entry_id}")
    def history_details(entry_id: int, download: bool = False):
        details = lib.history_record(entry_id)
        if details is None:
            raise HTTPException(404, "Registro indisponível")
        if download:
            return Response(details, media_type="application/json", headers={
                "Content-Disposition": f'attachment; filename="historico-{entry_id}.json"'
            })
        limit = 12000
        if len(details) <= limit:
            details = json.dumps(json.loads(details), ensure_ascii=False, indent=2)
        return {"preview": details[:limit], "truncated": len(details) > limit}
    @app.get("/api/suggestions")
    def suggestions(): return lib.suggestions()
    @app.post("/api/suggestions/context")
    def context(): return lib.suggest_context()
    @app.post("/api/suggestions/resolve")
    def resolve(body:Suggestion): return lib.resolve_suggestion(body.photo_id,body.name,body.source,body.accept)
    app.mount("/static",StaticFiles(directory=WEB),name="static")
    if frontend:
        app.mount("/_next", StaticFiles(directory=frontend / "_next"), name="frontend")

    @app.get("/")
    def index():
        if index_page is None:
            return FileResponse(WEB / "index.html")
        return Response(index_page, media_type="text/html", headers={"Content-Security-Policy": index_policy})
    return app
