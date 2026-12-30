"""Supplementary page FTS. Never modify the authoritative catalogue or PDF text index."""
from contextlib import closing, contextmanager
import json
from importlib.util import find_spec
from pathlib import Path
import re
import sqlite3
import threading
import time

if __package__:
    from . import page_engines as engines, fulltext_index as base, workspace, pdf_recycle
    from .search_paths import DATA, ROOT
else:
    import page_engines as engines, fulltext_index as base, workspace, pdf_recycle
    from library_paths import DATA, ROOT

NAME = "page-enhancements.sqlite3"
SCHEMA = """
CREATE TABLE IF NOT EXISTS enhanced(
 id INTEGER PRIMARY KEY AUTOINCREMENT, doc TEXT NOT NULL, stamp TEXT NOT NULL,
 page INTEGER NOT NULL, engine TEXT NOT NULL, ref INTEGER NOT NULL,
 version TEXT NOT NULL, UNIQUE(doc,page,engine,ref));
CREATE VIRTUAL TABLE IF NOT EXISTS enhanced_text USING fts5(
 body, tbl, math, tokenize='unicode61 remove_diacritics 2');
"""
VERSION = "1"
ROUTES = {"parse-info", "parse-start", "parse-stop"}


def path_for(data):
    p = Path(data) / NAME
    if p.resolve() != p or any(Path(str(p)+s).resolve() != Path(str(p)+s) for s in ("-wal","-shm","-journal")):
        raise ValueError("增强索引路径无效。")
    return p


def attach(db, data):
    path = path_for(data)
    if not path.is_file():
        return False
    db.execute("ATTACH DATABASE ? AS enhanced_db", (path.as_uri()+"?mode=ro",))
    if not db.execute("SELECT 1 FROM enhanced_db.sqlite_master WHERE name='enhanced_text'").fetchone():
        return False
    return bool(db.execute("SELECT 1 FROM enhanced_db.enhanced LIMIT 1").fetchone())


@contextmanager
def writer(data):
    with closing(sqlite3.connect(path_for(data),timeout=8)) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)
        yield conn


def save(conn, doc, stamp, page, engine, markdown, ref_only=False, version=VERSION):
    text, table, math = engines.sections(markdown)
    parts, _ = base.split_sections(text, ref_only)
    if not any(re.search(r"[^\W_]", part) for part in parts):
        return False
    # References never leak into typed fields on a mixed page.
    if all(parts):
        table = math = ""
    with conn:
        keys = (doc, page, engine)
        conn.execute("""DELETE FROM enhanced_text WHERE rowid IN
            (SELECT id FROM enhanced WHERE doc=? AND page=? AND engine=?)""", keys)
        conn.execute("DELETE FROM enhanced WHERE doc=? AND page=? AND engine=?", keys)
        for ref, body in enumerate(parts):
            if not body:
                continue
            rid = conn.execute("INSERT INTO enhanced(doc,stamp,page,engine,ref,version) VALUES(?,?,?,?,?,?)",
                               (doc,stamp,page,engine,ref,version)).lastrowid
            conn.execute("INSERT INTO enhanced_text(rowid,body,tbl,math) VALUES(?,?,?,?)",
                         (rid,body,base.clean(table),base.clean(math)))
    return True


def coverage(data):
    """Only count searchable pages. Multiple models can recognize the same page."""
    if not path_for(data).is_file() or not (data / "fulltext.sqlite3").is_file():
        return {},0
    with base.database(data/"fulltext.sqlite3") as db:
        if not attach(db,data):
            return {},0
        excluded = pdf_recycle.stored(data)
        db.create_function('is_recycled', 1, excluded.__contains__)
        counts=dict(db.execute("""
            WITH valid AS (
                SELECT DISTINCT e.engine,e.doc,e.page FROM enhanced_db.enhanced e
                JOIN main.docs d ON d.doc=e.doc AND d.stamp=e.stamp
                WHERE d.error='' AND e.page BETWEEN 1 AND d.pages AND NOT is_recycled(d.doc)
            )
            SELECT engine,count(*) FROM valid GROUP BY engine
            UNION ALL SELECT NULL,count(*) FROM (SELECT DISTINCT doc,page FROM valid)
        """))
        total=counts.pop(None)
        return counts,total


def count(data):
    return coverage(data)[0]


def parse_range(s):
    if not isinstance(s,str) or len(s)>120:
        raise ValueError("页码范围过长。")
    if not s.strip():
        return None
    out = set()
    for part in s.replace("，",",").split(","):
        m = re.fullmatch(r"\s*([1-9][0-9]{0,5})(?:\s*[-–]\s*([1-9][0-9]{0,5}))?\s*",part)
        if not m or not 0 <= int(m[2] or m[1])-int(m[1]) <= 5000:
            raise ValueError("页码请填写 1、3-5 或 1,3-5。")
        out.update(range(int(m[1]),int(m[2] or m[1])+1))
    return out


def tasks(data, root, req):
    """Only select live indexed PDF IDs. Browser parameters never contain paths."""
    selected = set(req["ids"])
    pending = req["scope"]=="pending"
    pages = None if pending else parse_range(req.get("range",""))
    files = {}
    excluded = pdf_recycle.stored(data)
    for pid, paper in workspace.catalog(data).items():
        if pending or pid in selected:
            for d in paper["docs"]:
                if d["id"] not in excluded and not d.get("missing") and (req.get("si") is True or d["role"]=="main"):
                    files[d["id"]] = (pid,d["path"])
    index = data / "fulltext.sqlite3"
    if not index.is_file():
        raise ValueError("请先增量更新全文索引。")
    with base.database(index) as db:
        rows = db.execute("SELECT n,doc,stamp,pages,scans,recognized,paper FROM docs WHERE error=''")
        for n,doc,stamp,total,scans,old,pid in rows:
            if doc not in files or files[doc][0] != pid:
                continue
            nums = sorted(set(json.loads(scans))-set(json.loads(old))) if pending else range(1,total+1)
            if not nums:
                continue
            f = (root / files[doc][1]).resolve()
            if not f.is_relative_to(root) or f.suffix.lower() != ".pdf":
                raise ValueError("目录中有无效文献路径。")
            for page in nums:
                if (pages is None or page in pages) and 1<=page<=total:
                    yield (doc,stamp,page,f,n)


class Controller:
    """One cancellable, resumable job per standalone reader."""
    def __init__(self, data=DATA, root=ROOT):
        self.data, self.root = data, root
        self.lock = threading.RLock()
        self.cancel = threading.Event()
        self.job = {"running":False,"state":"idle"}
        self.checked = {}

    def update(self, **values):
        with self.lock:
            self.job.update(values)

    def handle(self, op, req):
        with self.lock:
            if op == "parse-stop":
                if self.job["running"]:
                    self.cancel.set()
                    self.update(state="stopping")
            elif op == "parse-start":
                if self.job["running"]:
                    raise ValueError("已有解析任务在运行。")
                engine = req.get("engine")
                port = engines.settings(engine,req.get("port",0))
                scope = req.get("scope")
                if scope not in ("test","papers","pending"):
                    raise ValueError("请选择解析范围。")
                ids = req.get("ids",[]) if scope=="papers" else []
                if scope=="papers" and (not isinstance(ids,list) or not 1<=len(ids)<=20000 or
                        not all(isinstance(k,str) and re.fullmatch(r"[a-f0-9]{20}",k) for k in ids)):
                    raise ValueError("请先选择一篇或多篇论文。")
                if scope=="papers":
                    parse_range(req.get("range",""))
                self.cancel.clear()
                self.job = dict(running=True,state="starting",scope=scope,engine=engine,port=port,
                                done=0,total=0,saved=0,skipped=0,failed=0,empty=0,message="",
                                started=time.time())
                threading.Thread(target=self.run,args=({**req,"ids":ids,"engine":engine,"port":port},),
                                 name="ShanHai-parse",daemon=True).start()
            elif op != "parse-info":
                raise ValueError("未知的解析操作。")
            counts, unique_pages = coverage(self.data)
            home = engines.mineru_exe(self.data).parents[2]
            models = home/"mineru-models/models/MinerU-4.5_models_onnx"
            local = {"local":find_spec("rapidocr_onnxruntime") is not None,
                     "mineru":engines.mineru_exe(self.data).is_file() and
                     (models/"Layout/PP-DocLayoutV4/inference.onnx").is_file() and
                     all((models/k).is_dir() for k in ("MFR","OCR","Table"))}
            vision = home / "vision" / engines.mineru_exe(self.data).relative_to(home/"mineru")
            for key in ("dtocr","paddle"):
                local[key] = local["mineru"] and vision.is_file() and all(
                    (home/key/f).is_file() for f in ("model.safetensors","config.json","tokenizer.json"))
            return dict(job=self.job.copy(),counts=counts,recognizedPages=unique_pages,
                        checked=self.checked.copy(),local=local)

    def run(self, req):
        engine, port = req["engine"], req["port"]
        state, message = "finished", ""
        try:
            if req["scope"] == "test":
                self.update(state="testing",total=1)
                with engines.session(self.data,engine,port,self.cancel) as read:
                    text, _, _ = engines.sections(read(engines.sample()))
                    if not re.search(r"520|vasp|shanhai", text,re.I):
                        raise engines.EngineError("未识别出样例关键词，请检查模型。")
                with self.lock:
                    self.checked[engine]=port
                self.update(done=1)
                message="样例识别成功。" + ("  VASP · 520 eV" if re.search("vasp",text,re.I) and "520" in text else "")
            else:
                self.process(req)
        except engines.EngineError as exc:
            state, message = "error", str(exc)
            with self.lock:
                self.checked.pop(engine,None)
        except (ValueError, OSError, ImportError, sqlite3.Error, RuntimeError) as exc:
            state, message = "error", "请检查本机模型、文献和索引。"+type(exc).__name__
        except Exception as exc:
            state, message = "error", "解析异常，已保留原索引。"+type(exc).__name__
        finally:
            if self.cancel.is_set():
                state,message="cancelled","已停止，已完成的页面会保留。"
            self.update(running=False,state=state,message=message,finished=time.time())

    def process(self, req):
        import pypdfium2 as pdfium
        engine, port = req["engine"],req["port"]
        revision = f"{VERSION}:{port}"
        plan = list(tasks(self.data,self.root,req))
        total = len(plan)
        self.update(total=total,state="running")
        if not total:
            raise engines.EngineError("范围内没有可处理的已索引页面，请检查页码、选择或扫描页状态。")
        with writer(self.data) as out:
            known = set(out.execute("SELECT doc,stamp,page FROM enhanced WHERE engine=? AND version=?",
                                    (engine,revision)))
            todo = [t for t in plan if t[:3] not in known or req.get("force") is True]
            skipped = total-len(todo)
            self.update(skipped=skipped,done=skipped)
            if not todo or self.cancel.is_set():
                return
            ok = bad = empty = 0
            with engines.session(self.data,engine,port,self.cancel) as read:
                for doc,stamp,page,f,n in todo:
                    if self.cancel.is_set():
                        break
                    try:
                        if base.file_stamp(f) != stamp:
                            raise OSError("Changed file")
                        with closing(pdfium.PdfDocument(f)) as pdf, closing(pdf[page-1]) as source:
                            png=engines.render(source)
                        markdown=read(png)
                        if self.cancel.is_set():
                            break
                        if base.file_stamp(f)!=stamp:
                            raise OSError("Changed file")
                        rid=n*base.STRIDE+page*2
                        with base.database(self.data/"fulltext.sqlite3") as db:
                            if not db.execute("SELECT 1 FROM docs WHERE n=? AND doc=? AND stamp=?", (n,doc,stamp)).fetchone():
                                raise OSError("Stale index")
                            rows=list(db.execute("SELECT rowid FROM pages WHERE rowid BETWEEN ? AND ?",(rid,rid+1)))
                        if save(out,doc,stamp,page,engine,markdown,rows==[(rid+1,)],revision):
                            ok+=1
                        else:
                            empty+=1
                    except engines.EngineError:
                        raise
                    except (OSError, ValueError, IndexError, RuntimeError):
                        bad+=1
                    self.update(saved=ok,failed=bad,empty=empty,done=skipped+ok+bad+empty)
