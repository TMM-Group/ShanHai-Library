"""ShanHai Library. Python 3.10+, optional local PDF search."""
import argparse
from src import grouping, intake
from importlib.util import find_spec
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from zipfile import ZipFile, ZIP_DEFLATED

APP = Path(__file__).resolve().parents[1]
SETTINGS = APP / "settings.local.json"
CATEGORIES = ["光电与光学", "铁电与多铁", "压电与机电耦合", "热导率与热输运", "机器学习与人工智能",
              "磁性与自旋", "电子结构与量子材料", "能源与电化学", "力学与结构材料", "其他与交叉", "待核实"]
FILENAME = re.compile(r"^(\d{4})-(.+?)-(.+)$")
SUPPLEMENT = re.compile(r"[-_]SI(?:[-_ ]?\d+)?$", re.I)
LIST_FIELDS = ("authors", "tags", "software")
TEXT_FIELDS = ("title_en", "title_zh", "abstract_zh", "abstract_en", "year", "journal", "journal_abbr", "doi",
               "arxiv_id", "volume", "issue", "pages", "article_number", "publication_doi",
               "publication_url", "publication_status", "evidence")
DEFAULT = {"library": "library", "reader": "", "port": 18764, "categories": CATEGORIES}


def read_json(path, default):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else default


def atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(text)
        except BaseException:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def write_json(path, value):
    atomic(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def config():
    c = {**DEFAULT, **read_json(SETTINGS, {})}
    validate_settings(c)
    return c


def validate_settings(c):
    if not isinstance(c["port"], int) or not 1024 <= c["port"] <= 65535:
        raise ValueError("Port must be between 1024 and 65535.")
    if not isinstance(c["categories"], list) or not c["categories"]:
        raise ValueError("Configure at least one category.")
    for name in c["categories"]:
        grouping.check_name(name)


def root_for(c):
    return (APP / Path(c["library"]).expanduser()).resolve()


def scaffold(c):
    root = root_for(c)
    root.mkdir(parents=True, exist_ok=True)
    for name in [".shanhai", "Inbox"]:
        folder = root / name
        if not folder.resolve().is_relative_to(root):
            raise ValueError("Folder points outside the library: " + str(folder))
        folder.mkdir(exist_ok=True)
    return root


@contextmanager
def locked(root):
    with (root / ".shanhai/write.lock").open("a+b") as f:
        if not f.tell():
            f.write(b"0"); f.flush()
        f.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            grouping.recover(root)
            yield
        finally:
            f.seek(0)
            if os.name == "nt":
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(f, fcntl.LOCK_UN)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def stamp(path):
    s = path.stat()
    return [s.st_size, s.st_mtime_ns]


def scan(root, categories, old, reviews):
    from . import pdf_recycle
    recycled = pdf_recycle.stored(root / ".shanhai")
    previous = {d["id"]: (p["id"], d) for p in old for d in p["docs"]}
    by_path = {d["path"]: d for _, d in previous.values()}
    files, messages = {}, []
    for category in categories:
        def onerror(error):
            raise error
        for directory, dirs, names in os.walk(root / category, onerror=onerror):
            dirs[:] = sorted(d for d in dirs if not d.startswith((".", "_")) and not (Path(directory)/d).is_symlink())
            for name in sorted(names):
                path = Path(directory) / name
                if path.suffix.lower() != ".pdf" or not path.resolve().is_relative_to(root):
                    continue
                rel = path.relative_to(root).as_posix()
                sig = stamp(path)
                prev = by_path.get(rel, {})
                sha = prev["sha256"] if prev.get("stamp")==sig else digest(path)
                if sig != stamp(path):
                    raise ValueError("PDF changed during scan; please retry: " + rel)
                ident = sha[:20]
                doc = {"id": ident, "sha256": sha, "path": rel, "stamp": sig, "role": "main"}
                if ident in files:
                    current = files[ident]
                    if current["sha256"] != sha:
                        raise ValueError("Hash prefix collision: " + rel)
                    if ident in previous and previous[ident][1]["path"] == rel:
                        files[ident], doc = doc, current
                    messages.append("Duplicate / 重复副本: " + doc["path"])
                else:
                    files[ident] = doc
    for ident, (_, doc) in previous.items():
        if ident in files and files[ident]["sha256"] != doc["sha256"]:
            raise ValueError("Hash collision for " + ident)
    prior = {p["id"]: p for p in old}
    papers, parents, supplements = {}, {}, []
    now = datetime.now(timezone.utc).isoformat()
    for ident, doc in files.items():
        path = Path(doc["path"])
        old_role = previous.get(ident, ("", {}))[1].get("role")
        if old_role == "si" or (not old_role and SUPPLEMENT.search(path.stem)):
            doc["role"] = "si"
            supplements.append(doc)
            continue
        match = FILENAME.fullmatch(path.stem)
        if not match and ident not in prior:
            messages.append("Rename / 请规范命名: " + doc["path"])
            continue
        if ident in prior:
            p = {**prior[ident], "docs": [doc]}
        else:
            year, journal, title = match.groups()
            p = {"id": ident, "year": year, "journal_abbr": journal, "title_zh": title,
                 "added": now, "docs": [doc]}
        p["category"] = path.parts[0]
        papers[ident] = p
        parents[(path.parent.as_posix().casefold(), path.stem.casefold())] = ident
    for ident, p in prior.items():
        if ident not in papers and ident in recycled:
            papers[ident] = {**p, "docs": [p["docs"][0]]}
        elif ident not in papers:
            papers[ident] = {**p, "docs": [{**p["docs"][0], "missing": True}]}
            messages.append("Missing / 正文待定位: " + p["docs"][0]["path"])
    for doc in supplements:
        path = Path(doc["path"])
        key = (path.parent.as_posix().casefold(), SUPPLEMENT.sub("", path.stem).casefold())
        parent = parents.get(key) or previous.get(doc["id"], (None,))[0]
        if parent in papers:
            papers[parent]["docs"].append(doc)
        else:
            messages.append("Unmatched SI / 请核对正文文件名: " + doc["path"])
    for ident, (parent, doc) in previous.items():
        if doc["role"]=="si" and ident not in files and parent in papers:
            papers[parent]["docs"].append({**doc,"missing":True})
            messages.append("Missing SI / 附件待定位: " + doc["path"])
    for p in papers.values():
        p.update(reviews.get(p["id"], {}))
    return sorted(papers.values(), key=lambda p:(p["added"],p["id"]),reverse=True), messages


def write_page(root, papers, groups, identity, port):
    payload = {"papers":papers, "library":identity["id"], "token":identity["token"], "port":port,
               "categories":groups, "revision":grouping.revision(papers, groups)}
    from src.workspace import render
    atomic(root/"index.html",render(payload))


def update(c, edits=None, add_categories=()):
    root = scaffold(c)
    state = root / ".shanhai"
    with locked(root):
        identity = read_json(state/"identity.json", {})
        if not identity:
            identity = {"id": secrets.token_hex(12), "token": secrets.token_urlsafe(32)}
            write_json(state/"identity.json", identity)
        seed = c["categories"] if not (state/"catalog.json").exists() else add_categories
        for name in seed:
            grouping.check_name(name)
            path = root / name
            if grouping.redirected(path):
                raise ValueError("Category points outside its folder: " + name)
            path.mkdir(exist_ok=True)
        groups = grouping.categories(root)
        old = read_json(state/"catalog.json", [])
        reviews = read_json(state/"reviews.json", {})
        papers, messages = scan(root,groups,old,reviews)
        if edits is not None:
            valid = {p["id"] for p in papers}
            for ident, patch in edits.items():
                if ident not in valid:
                    raise ValueError("Unknown paper ID: "+ident)
                reviews[ident] = {**reviews.get(ident,{}), **patch}
            for p in papers:
                p.update(reviews.get(p["id"],{}))
            write_json(state/"reviews.json", reviews)
        write_json(state/"catalog.json", papers)
        write_page(root, papers, groups, identity, c["port"])
        for path in sorted([*root.glob("*"), *(root/"Inbox").glob("*")]):
            if path.is_file() and path.suffix.lower()==".pdf":
                messages.append("To file / 待归档: "+str(path.relative_to(root)))
    for msg in messages:
        print(msg)
    print(f"{len(papers)} papers / 篇文献 · {sum(len(p['docs']) for p in papers)} PDF records · {root/'index.html'}")
    return papers, identity


def load_edits(path):
    rows = read_json(Path(path), None)
    if not isinstance(rows,dict) or not isinstance(rows.get("papers"),list):
        raise ValueError('Expected {"papers": [...]}')
    result = {}
    for row in rows["papers"]:
        if not isinstance(row,dict):
            raise ValueError("Invalid review row")
        ident = row.get("id","")
        if not isinstance(ident,str) or not re.fullmatch("[0-9a-f]{20}",ident) or ident in result:
            raise ValueError("Invalid or repeated paper ID")
        patch = {}
        for key,value in row.items():
            if key in TEXT_FIELDS and isinstance(value,str):
                if value.strip():
                    patch[key] = value.strip()
            elif key in LIST_FIELDS and isinstance(value,list) and all(isinstance(x,str) for x in value):
                if value:
                    patch[key] = list(dict.fromkeys(x.strip() for x in value if x.strip()))
            elif key not in ("id","file"):
                raise ValueError("Unexpected field or type: "+key)
        result[ident] = patch
    return result


def physical(root, doc):
    from . import pdf_recycle
    if doc['id'] in pdf_recycle.stored(root/'.shanhai'):
        raise ValueError('PDF in library trash / 正文已移入回收站。')
    # Windows temporary folders can be supplied through a short (8.3) alias.
    root = root.resolve()
    path=(root/doc["path"]).resolve()
    if doc.get("missing") or not path.is_relative_to(root) or path.suffix.lower()!=".pdf" or not path.is_file():
        raise ValueError("PDF unavailable / 请更新索引: "+doc["path"])
    if stamp(path)!=doc["stamp"] and digest(path)!=doc["sha256"]:
        raise ValueError("PDF content changed. Run update-index.cmd first: "+doc["path"])
    return path


def desktop(action,path,c):
    if action=="open" and c["reader"]:
        exe=Path(c["reader"]).expanduser()
        if not exe.is_file():
            raise ValueError("Reader path not found / 阅读器路径无效: "+str(exe))
        subprocess.Popen([str(exe), str(path)])
    elif os.name=="nt":
        if action=="open":
            os.startfile(str(path))
        else:
            explorer = Path(os.environ["WINDIR"])/"explorer.exe"
            subprocess.Popen(f'"{explorer}" /select,"{path}"', executable=str(explorer))
    elif sys.platform=="darwin":
        subprocess.Popen(["open",str(path)] if action=="open" else ["open","-R",str(path)])
    else:
        subprocess.Popen(["xdg-open",str(path if action=="open" else path.parent)])


def zip_selection(root,papers,ids,si,dest):
    if type(si) is not bool or not isinstance(ids,list) or not ids or len(ids)>len(papers):
        raise ValueError("Invalid selection")
    lookup={p["id"]:p for p in papers}
    with ZipFile(dest,"w",compression=ZIP_DEFLATED,compresslevel=1,allowZip64=True,strict_timestamps=False) as z:
        for ident in dict.fromkeys(ids):
            if ident not in lookup:
                raise ValueError("Selection has changed; refresh the index.")
            for d in lookup[ident]["docs"]:
                if d["role"]=="main" or si:
                    path=physical(root,d)
                    z.write(path,d["path"])


def serve(c, browser=True, auto_index=True):
    _, identity = update(c)
    root=root_for(c)
    from src.search_service import Service, ROUTES, launch
    finder=Service(root,desktop=True)
    address=f"127.0.0.1:{c['port']}"
    origin="http://"+address
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def reply(self,code,data=b"",kind="text/plain; charset=utf-8"):
            self.send_response(code)
            self.send_header("Content-Type",kind)
            self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store")
            self.end_headers()
            self.wfile.write(data)

        def end_headers(self):
            if self.headers.get("Origin")=="null" and self.headers.get("Host")==address and self.path.startswith("/action/"):
                self.send_header("Access-Control-Allow-Origin","null")
                self.send_header("Vary","Origin")
            super().end_headers()

        def do_OPTIONS(self):
            if (self.headers.get("Host")!=address or self.headers.get("Origin")!="null" or
                    self.path not in ROUTES and self.path not in ("/action/open","/action/reveal","/action/zip","/action/group") or
                    self.headers.get("Access-Control-Request-Method")!="POST" or
                    self.headers.get("Access-Control-Request-Headers","").lower().strip()!="x-library-token"):
                return self.reply(403)
            self.send_response(204)
            self.send_header("Access-Control-Allow-Methods","POST")
            self.send_header("Access-Control-Allow-Headers","X-Library-Token")
            if self.headers.get("Access-Control-Request-Private-Network")=="true":
                self.send_header("Access-Control-Allow-Private-Network","true")
            self.end_headers()

        def do_GET(self):
            if self.headers.get("Host")!=address:
                return self.reply(403)
            if self.path=="/health":
                return self.reply(200,identity["id"].encode())
            match=re.fullmatch(r"/pdf/([0-9a-f]{20})",self.path)
            if match:
                try:
                    papers=read_json(root/".shanhai/catalog.json",[])
                    doc=next(d for p in papers for d in p["docs"] if d["id"]==match[1])
                    path=physical(root,doc)
                    with path.open("rb") as source:
                        self.send_response(200)
                        self.send_header("Content-Type","application/pdf")
                        self.send_header("X-Content-Type-Options","nosniff")
                        self.send_header("Cache-Control","no-store")
                        self.send_header("Content-Length",str(path.stat().st_size))
                        self.end_headers()
                        shutil.copyfileobj(source,self.wfile)
                    return
                except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):
                    return
                except (StopIteration,OSError,ValueError):
                    return self.reply(404)
            if self.path=="/":
                from src.workspace import http_page
                return self.reply(200,http_page((root/"index.html").read_text("utf8")).encode(),"text/html; charset=utf-8")
            self.reply(404)

        def do_POST(self):
            if (self.headers.get("Host")!=address or self.headers.get("Origin") not in (origin,"null") or
                not hmac.compare_digest(self.headers.get("X-Library-Token","").encode(),identity["token"].encode())):
                return self.reply(403)
            try:
                size=int(self.headers.get("Content-Length","0"))
                if not 0<size<=4*1024*1024:
                    return self.reply(413)
                value=json.loads(self.rfile.read(size))
                if not isinstance(value,dict):
                    raise ValueError("Invalid request")
                if self.path in ROUTES:
                    if size>120000 and self.path.rsplit("/",1)[1] not in ("write","compare-export","compare-ai","merge","compare"):
                        return self.reply(413)
                    response=finder.handle(self.path.rsplit("/",1)[1],value)
                    return self.reply(200,json.dumps(response,ensure_ascii=False).encode(),"application/json")
                if self.path == "/action/group":
                    with locked(root):
                        papers = read_json(root/".shanhai/catalog.json", [])
                        def publish(rows, groups):
                            write_json(root/".shanhai/catalog.json", rows)
                            write_page(root, rows, groups, identity, c["port"])
                        result = grouping.apply(root, papers, value, publish)
                    return self.reply(200, json.dumps(result, ensure_ascii=False).encode("utf8"), "application/json")
                papers=read_json(root/".shanhai/catalog.json",[])
                if self.path=="/action/zip":
                    with tempfile.TemporaryFile("w+b") as out:
                        zip_selection(root,papers,value.get("ids"),value.get("si"),out)
                        size=out.tell();out.seek(0)
                        self.send_response(200)
                        self.send_header("Content-Type","application/zip")
                        self.send_header("Content-Length",str(size))
                        self.send_header("Content-Disposition",'attachment; filename="ShanHai-PDFs.zip"')
                        self.send_header("Cache-Control","no-store")
                        self.end_headers()
                        shutil.copyfileobj(out,self.wfile)
                    return
                if self.path not in ("/action/open","/action/reveal"):
                    return self.reply(404)
                doc=next((d for p in papers for d in p["docs"] if d["id"]==value.get("id")),None)
                if not doc:
                    return self.reply(404)
                desktop(self.path.rsplit("/",1)[1],physical(root,doc),c)
                self.reply(204)
            except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):
                return  # The browser cancelled the previous query or closed the tab.
            except (grouping.Conflict, FileExistsError) as e:
                self.reply(409, str(e).encode("utf8"))
            except (ValueError,OSError,TypeError,KeyError,RuntimeError) as e:
                self.reply(400,str(e).encode("utf8"))
    try:
        server=ThreadingHTTPServer(("127.0.0.1",c["port"]),Handler)
    except OSError:
        from urllib.request import ProxyHandler, build_opener
        try:
            with build_opener(ProxyHandler({})).open(origin+"/health",timeout=2) as r:
                same=r.read(64).decode()==identity["id"]
        except (OSError,ValueError):
            same=False
        if not same:
            raise ValueError("Port in use. Select another with configure --port.")
        if browser:
            webbrowser.open(origin)
        return
    with server:
        if auto_index and find_spec("pypdfium2"):
            finder.worker=launch(root)
        print(origin,flush=True)
        if browser:
            webbrowser.open(origin)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def setup(c):
    from tkinter import Tk,filedialog,messagebox
    app=Tk();app.withdraw()
    try:
        path=filedialog.askdirectory(title="选择文献库 / Choose your library folder",parent=app)
        if not path:
            return False
        custom=messagebox.askyesnocancel("PDF reader / 阅读器","选择福昕等阅读器的可执行文件？\nChoose a reader executable?\n\nYes: select program    No: system PDF default",parent=app)
        if custom is None:
            return False
        reader=""
        if custom:
            reader=filedialog.askopenfilename(title="选择 PDF 阅读器 / Choose reader executable",parent=app)
            if not reader:
                return False
        c.update(library=path,reader=reader)
        return True
    finally:
        app.destroy()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    for cmd in ("setup","init","update"):
        sub.add_parser(cmd)
    cfg=sub.add_parser("configure")
    cfg.add_argument("--library");cfg.add_argument("--reader");cfg.add_argument("--system-reader",action="store_true")
    cfg.add_argument("--port",type=int);cfg.add_argument("--add-category",action="append",default=[])
    op=sub.add_parser("open");op.add_argument("--no-browser",action="store_true")
    op.add_argument("--no-index",action="store_true",help="Skip the background index refresh")
    template=sub.add_parser("review-template");template.add_argument("output");template.add_argument("--all",action="store_true")
    imp=sub.add_parser("import-review");imp.add_argument("file")
    inbox=sub.add_parser("inbox-template");inbox.add_argument("output")
    filing=sub.add_parser("file-inbox");filing.add_argument("plan");filing.add_argument("--apply",action="store_true")
    mcp=sub.add_parser("mcp",help="Read-only local MCP server on stdio")
    mcp.add_argument("--library")
    mcp.add_argument("--with-excerpts",action="store_true")
    index=sub.add_parser("fulltext",help="Build the local PDF index")
    index.add_argument("--library")
    index.add_argument("--ocr",action="store_true")
    index.add_argument("--rebuild",action="store_true")
    args=parser.parse_args();c=config()
    if args.command=="mcp":
        from src.mcp_server import main as serve_mcp
        return serve_mcp(args.library,args.with_excerpts)
    if args.command=="fulltext":
        from src import search_paths
        search_paths.use(args.library or root_for(c))
        if not search_paths.CATALOG.is_file():
            raise ValueError("Run update first.")
        from src.fulltext_index import run
        return run(args.ocr,args.rebuild)
    if args.command=="setup":
        if not setup(c):
            return
        write_json(SETTINGS,c)
    elif args.command=="configure":
        if args.reader and args.system_reader:
            parser.error("Choose either --reader or --system-reader.")
        if args.library: c["library"]=str(Path(args.library).expanduser().resolve())
        if args.reader:
            exe=Path(args.reader).expanduser().resolve()
            if not exe.is_file(): parser.error("Reader executable does not exist.")
            c["reader"]=str(exe)
        if args.system_reader:c["reader"]=""
        if args.port is not None:c["port"]=args.port
        c["categories"]=list(dict.fromkeys([*c["categories"],*args.add_category]))
        validate_settings(c)
        write_json(SETTINGS,c)
    elif args.command=="inbox-template":
        out=Path(args.output)
        if out.exists():parser.error("Output exists. Choose a new file name.")
        root=scaffold(c)
        rows=[{"source":p.relative_to(root).as_posix(),"sha256":digest(p),"destination":""} for p in intake.source_files(root)]
        write_json(out,{"files":rows});print("Inbox PDFs:",len(rows));return
    elif args.command=="file-inbox":
        root=scaffold(c)
        with locked(root):
            old=read_json(root/".shanhai/catalog.json",[])
            groups=grouping.categories(root)
            existing,_=scan(root,groups,old,{})
            actions=intake.prepare(root,groups,read_json(Path(args.plan),None),existing,digest,FILENAME)
            for status,src,dst,_ in actions: print(status,src.relative_to(root),"->",dst.relative_to(root) if dst else "pending")
            if args.apply:intake.execute(actions,digest)
        if args.apply:update(c)
        else: print("Preview only. Add --apply to file the approved rows.")
        return
    elif args.command=="open":
        if not args.no_browser and not SETTINGS.exists():
            if not setup(c):
                return
            write_json(SETTINGS,c)
        return serve(c,not args.no_browser,not args.no_index)
    elif args.command=="import-review":
        update(c,load_edits(args.file));return
    elif args.command=="review-template":
        path=Path(args.output)
        if path.exists():parser.error("Output exists. Choose a new file name.")
        papers,_=update(c)
        rows=[]
        for p in papers:
            if p["docs"][0].get("missing") or (p.get("evidence") and not args.all):continue
            row={"id":p["id"],"file":p["docs"][0]["path"]}
            row.update({k:p.get(k,"") for k in TEXT_FIELDS})
            row.update({k:p.get(k,[]) for k in LIST_FIELDS})
            rows.append(row)
        write_json(path,{"papers":rows});print("Review rows:",len(rows));return
    update(c, add_categories=args.add_category if args.command=="configure" else ())
    if args.command=="update" and find_spec("pypdfium2"):
        from src.fulltext_index import run
        run()
