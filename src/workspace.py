"""Shared project services for the portable desktop app, DSH and older catalogues."""
import base64
import gzip
from functools import lru_cache
import json
from pathlib import Path
import re
import threading

APP = Path(__file__).resolve().parents[1]
EXTRA = ("children","state","write","related","duplicates","merge","unmerge","resolve",
         "compare","compare-ai","compare-export","fields","catalog","within")
LOCK = threading.RLock()
_cache = {}


def enrich(data, rows):
    """Join optional catalogue supplements without writing anything to the PDF library."""
    def mapping(filename):
        f = data/filename
        if f.is_file() and f.resolve() == f:
            return json.loads(f.read_text("utf8"))
        return {}
    citations = mapping("citation_metadata.json")
    software = mapping("software_evidence.json")
    for row in rows:
        cite = row.get("citation") or citations.get(row["id"], [None,{}])[1] or {}
        for key in ("volume","issue","pages","authors"):
            if not row.get(key) and cite.get(key):
                row[key]=cite[key]
        # The local importer records the PDF length in pages. Citation pages are
        # independent, and may only be present in the cached journal metadata.
        if "documents" in row and type(row.get("pages")) is int:
            row["pdf_page_count"]=row["pages"]
            if cite.get("pages"):
                row["citation_pages"]=str(cite["pages"])
        if cite.get("article") and not row.get("article_number"):
            row["article_number"]=cite["article"]
        # Strict APS article IDs only. Never infer a locator from a generic DOI suffix.
        aps=re.fullmatch(r"(?:https?://(?:dx\.)?doi\.org/)?10\.1103/(?:PhysRev(?:[ABCDE]|X|Lett|Applied|Fluids|Materials|Research|AccelBeams|PhysEducRes)|RevModPhys)\.(\d+)\.(\d{6})",
                         (row.get("doi") or "").strip(),re.I)
        if aps and str(row.get("volume"))==aps[1] and not row.get("article_number"):
            row["article_number"]=aps[2]
        if not row.get("abstract_en") and row.get("source_excerpt_en"):
            row["abstract_en"]=row["source_excerpt_en"]
        if row.get("publication"):
            for key in ("doi","url","status"):
                row.setdefault("publication_"+key,row["publication"].get(key))
        if "documents" in row:
            row["docs"]=[dict(id=d["id"],role="main" if row["id"]==d["id"] else "si",
                               path=d["pdf_path"],missing=bool(d.get("missing"))) for d in row["documents"]]
        if software:
            labels={name for doc in row.get("docs",[]) for name in software.get(doc["id"],{})}
            if labels:
                row["software"]=sorted(labels,key=str.casefold)
    return rows


def catalog(data):
    files=[data/n for n in ("catalog.json","citation_metadata.json","software_evidence.json")]
    key=tuple((str(f),f.stat().st_mtime_ns,f.stat().st_size) for f in files if f.is_file())
    with LOCK:
        if key not in _cache:
            payload=json.loads(files[0].read_text("utf-8-sig"))
            rows=payload["papers"] if isinstance(payload,dict) else payload
            rows=enrich(data,rows)
            _cache.clear()
            _cache[key]={r["id"]:r for r in rows}
        return _cache[key]


def compact(p):
    fields=("id","year","category","journal","journal_abbr","title_en","title_zh","authors","doi",
            "arxiv_id","software","tags","summary_kind","processing","added_at","publication_status")
    row={k:p[k] for k in fields if p.get(k)}
    row["docs"]=[{k:d[k] for k in ("id","role","path","missing") if k in d} for d in p["docs"]]
    row["lazy"]=True
    return row


def fields(p):
    return {k:p[k] for k in ("id","abstract_zh","abstract_en","summary_kind","read_scope","volume",
            "pages","pdf_page_count","citation_pages","issue","article_number","publication_url","publication_status","publication_doi",
            "original_names","evidence") if p.get(k)}


def render(payload,frame=False):
    def source(name):
        return (APP/"src"/name).read_text("utf8")
    layout=(APP/"templates/library.html").read_text("utf8")
    css="\n".join(source(k) for k in ("library.css","studio.css","comparison.css","parsing.css"))
    js=source("library.js").replace("/* SEARCH_SCRIPT */",source("search.js")+"\n"+source("parsing.js")).replace("/* STUDIO */",source("studio.js"))
    js=source("comparison.js")+"\n;\n"+js
    if frame:
        js=(APP/"dsh/frame.js").read_text("utf8")+"\n;\n"+js
    rows=payload["papers"]
    encoded=""
    if len(rows)>100 and not frame:
        payload={**payload,"papers":[compact(r) for r in rows[:25]],"total":len(rows)}
        # An offline catalogue stays usable without executing a script from the data directory.
        if not frame:
            raw=json.dumps([compact(r) for r in rows],ensure_ascii=False,separators=(",",":")).encode()
            encoded=base64.b64encode(gzip.compress(raw,compresslevel=2,mtime=0)).decode("ascii")
    jsdata=json.dumps(payload,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c").replace("&","\\u0026")
    return (layout.replace("/* APP_STYLE */",css).replace("/* APP_SCRIPT */",js)
            .replace("<!-- OFFLINE -->",encoded).replace("__LIBRARY_JSON__",jsdata))


def http_page(html):
    return re.sub(r'(<script id="offline-data" type="application/octet-stream">)[A-Za-z0-9+/=]+',r'\1',html)


def service(data, op, req):
    if not isinstance(req,dict) or op not in EXTRA:
        raise ValueError("Unsupported operation")
    data=Path(data)
    if op=="children":
        if __package__:
            from . import grouping,subfolders
            root=data.parent
            groups=grouping.categories(root)
            check=grouping.check_name
        else:
            import subfolders,library_changes
            from library_paths import ROOT as root
            groups=json.loads((data/"catalog.json").read_text("utf8"))["categories"]
            check=library_changes.folder
        return {"items":subfolders.children(root,groups,req["path"],check)}
    if op=="catalog":
        rows=catalog(data)
        offset=max(0,int(req.get("offset",0)))
        size=max(1,min(20000,int(req.get("limit",20000))))
        from itertools import islice
        return dict(items=[compact(p) for p in islice(rows.values(),offset,offset+size)],total=len(rows))
    if op=="fields":
        ids=req.get("ids")
        if not isinstance(ids,list) or len(ids)>300:
            raise ValueError("Invalid selection")
        rows=catalog(data)
        return dict(items=[fields(rows[i]) for i in ids if i in rows])
    if op=="within":
        if __package__:
            from . import local_search
        else:
            import local_search
        q=req.get("q","")
        ident=req.get("id")
        if not q or ident not in catalog(data):
            raise ValueError("Invalid paper or query")
        search=local_search.Search()
        results=search.find({"q":q,"si":True,"refs":True,"expand":False,"enhanced":req.get("enhanced",True)})
        return {"items":search.evidence(dict(key=results["key"],ids=[ident],limit=100)).get(ident,[])}
    if op.startswith("compare"):
        if __package__:
            from . import comparison
        else:
            import comparison
        return comparison.handle(data,op,req)
    from . import pdf_recycle
    store=store_for(data)
    if op in ("merge","unmerge"):
        removed=pdf_recycle.stored(data)
        if removed:
            groups=store.handle("state")["versions"]
            members={req.get("id"),*req.get("ids",[])}
            if members & removed or any(members.intersection([pid,*ids]) and removed.intersection(ids)
                                          for pid,ids in groups.items()):
                raise ValueError("请在独立版中恢复回收站的 PDF 后再拆分或合并。")
    result=store.handle(op,req)
    if op in ("state","write","merge","unmerge") and "versions" in result:
        result["recycled"]=sorted(pdf_recycle.stored(data))
    return result


@lru_cache(maxsize=1)
def store_for(data):
    if __package__:
        from .research_store import ResearchStore
    else:
        from research_store import ResearchStore
    return ResearchStore(data)
