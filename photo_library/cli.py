from __future__ import annotations
import argparse
import csv
import json
import sys
from pathlib import Path
from .store import Library

def main():
    parser=argparse.ArgumentParser(prog="photo",description="Gerencie suas fotos localmente")
    sub=parser.add_subparsers(dest="cmd",required=True)
    scan=sub.add_parser("scan"); scan.add_argument("--path",required=True)
    scan.add_argument("--folders-csv", type=Path, help="CSV com coluna pasta; indexa somente os arquivos diretos de cada pasta")
    sub.add_parser("stats"); sub.add_parser("libraries"); sub.add_parser("history")
    search=sub.add_parser("search"); search.add_argument("q",nargs="?",default="")
    search.add_argument("--tag",action="append",default=[]); search.add_argument("--untagged",action="store_true")
    search.add_argument("--offset",type=int,default=0); search.add_argument("--limit",type=int,default=80)
    search.add_argument("--status",choices=["active","missing","quarantined"],default="active")
    tags=sub.add_parser("tags"); tg=tags.add_subparsers(dest="operation",required=True)
    tg.add_parser("list")
    t=tg.add_parser("create");t.add_argument("name")
    for op in ["rename","delete"]:
        t=tg.add_parser(op);t.add_argument("id",type=int)
        if op=="rename": t.add_argument("name")
        t.add_argument("--apply",action="store_true")
    edit=sub.add_parser("tag");edit.add_argument("ids",type=int,nargs="+");edit.add_argument("--add",action="append",default=[]);edit.add_argument("--remove",action="append",default=[]);edit.add_argument("--apply",action="store_true")
    plan=sub.add_parser("apply-plan");plan.add_argument("file",type=Path);plan.add_argument("--apply",action="store_true")
    dup=sub.add_parser("duplicates");dup.add_argument("--similarity",type=float,default=98);dup.add_argument("--limit",type=int,default=100)
    for op in ["quarantine","restore"]:
        p=sub.add_parser(op);p.add_argument("id",type=int);p.add_argument("--apply",action="store_true")
    sug=sub.add_parser("suggest");sug.add_argument("--visual",action="store_true");sug.add_argument("--label",action="append",default=[]);sug.add_argument("--checkpoint");sug.add_argument("--min-score",type=float,default=.30)
    sub.add_parser("suggestions")
    res=sub.add_parser("resolve");res.add_argument("id",type=int);res.add_argument("name");res.add_argument("source");res.add_argument("--accept",action="store_true");res.add_argument("--apply",action="store_true")
    serve = sub.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1", help="Endereço de escuta do painel")
    serve.add_argument("--port", type=int, default=8765)
    args=parser.parse_args()
    lib=Library()
    try:
        cmd=args.cmd
        if cmd=="serve":
            import uvicorn
            from .api import create_app
            uvicorn.run(create_app(lib), host=args.host, port=args.port)
            return
        if cmd=="scan":
            if args.folders_csv is None:
                value=lib.scan(args.path)
            else:
                with args.folders_csv.open(encoding="utf-8-sig", newline="") as stream:
                    reader = csv.DictReader(stream, delimiter=";")
                    if "pasta" not in (reader.fieldnames or []):
                        raise ValueError("O CSV deve conter a coluna pasta")
                    folders = [row["pasta"] for row in reader]
                def progress(done, total, _name):
                    if done == total or done % 500 == 0:
                        print(f"Processados {done}/{total} arquivos", file=sys.stderr, flush=True)
                value = lib.scan(args.path, progress, folders=folders)
        elif cmd=="stats": value=lib.stats()
        elif cmd=="libraries": value=lib.libraries()
        elif cmd=="history": value=lib.history()
        elif cmd=="search":
            if not 1<=args.limit<=500 or args.offset<0: raise ValueError("Limite 1–500; offset >=0")
            value=lib.photos(args.q,args.tag,args.status,args.untagged,args.limit,args.offset)
        elif cmd=="tags":
            if args.operation=="list": value=lib.tags()
            elif args.operation=="create": value={"id":lib.create_tag(args.name)}
            elif not args.apply: value={"dry_run":True,"operation":args.operation,"id":args.id}
            else: value=lib.change_tag(args.id,getattr(args,"name",None))
        elif cmd=="tag":
            value=[lib.update_tags(pid,args.add,args.remove) if args.apply else {"id":pid,"path":lib.get(pid)["path"],"add":args.add,"remove":args.remove,"dry_run":True} for pid in args.ids]
        elif cmd=="apply-plan":
            entries=json.loads(args.file.read_text(encoding="utf-8"))
            if not isinstance(entries,list): raise ValueError("Plano deve ser lista de itens")
            from .metadata import norm
            validated=[]
            for e in entries:
                if not isinstance(e,dict) or type(e.get("id")) is not int or set(e)-{"id","add","remove"}:
                    raise ValueError("Cada item deve conter id e listas add/remove")
                if not all(isinstance(e.get(k,[]),list) and all(isinstance(t,str) for t in e.get(k,[])) for k in ("add","remove")):
                    raise ValueError("Tags devem ser listas de strings")
                p=lib.get(e["id"])
                if p["status"]!="active": raise ValueError("Foto não disponível")
                validated.append({"id":p["id"],"add":norm(e.get("add",[])),"remove":norm(e.get("remove",[]))})
            value=[lib.update_tags(e["id"],e["add"],e["remove"]) for e in validated] if args.apply else {"dry_run":True,"plan":validated}
        elif cmd=="duplicates": value=lib.duplicates(args.similarity,args.limit)
        elif cmd in ("quarantine","restore"):
            value=getattr(lib,cmd)(args.id) if args.apply else {"dry_run":True,"operation":cmd,"photo":lib.get(args.id)}
        elif cmd=="suggest":
            if args.visual:
                if not args.checkpoint: raise ValueError("Informe --checkpoint com modelo local")
                from .classify import suggest_visual
                value=suggest_visual(lib,args.label,args.checkpoint,args.min_score)
            else: value=lib.suggest_context()
        elif cmd=="suggestions": value=lib.suggestions()
        elif cmd=="resolve":
            value=lib.resolve_suggestion(args.id,args.name,args.source,args.accept) if args.apply else {"dry_run":True,"id":args.id,"name":args.name,"accept":args.accept}
        print(json.dumps(value,ensure_ascii=False,indent=2))
    except Exception as e:
        print(json.dumps({"error":str(e)},ensure_ascii=False),file=sys.stderr)
        raise SystemExit(1)
if __name__=="__main__": main()
