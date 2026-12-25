"""Query the local PDF index. All MATCH expressions are built from quoted terms."""
from collections import OrderedDict
from functools import lru_cache
import json
import re
import secrets
import sqlite3
import threading
import time
import unicodedata

from .fulltext_index import database, DB, STRIDE, clean, DASH
from .topic_vectors import related, VECTORS

# Exact quotation bypasses the bilingual glossary. Additions do not require reindexing.
GLOSSARY = """
钛酸钡|BaTiO3|barium titanate|BTO
钛酸铅|PbTiO3|lead titanate
铁酸铋|BiFeO3|bismuth ferrite
铁电|铁电性|ferroelectric|ferroelectrics|ferroelectricity
铁电翻转|极化翻转|极化反转|polarization switching|polarisation switching|polarization reversal|ferroelectric switching
本体光伏|体光伏效应|bulk photovoltaic|BPVE
光伏|photovoltaic|photovoltaics
光电|optoelectronic|optoelectronics
太阳能电池|solar cell|solar cells
机器学习|machine learning
自发极化|spontaneous polarization|spontaneous polarisation
材料模拟|materials simulations|materials simulation
热输运|thermal transport|heat transport
电子结构|electronic structure
多铁|multiferroic|multiferroics
声子色散|phonon dispersion
位移电流|shift current
畴壁|domain wall|domain walls
太赫兹|terahertz|THz
激子|exciton|excitonic|excitons
压电|piezoelectric|piezoelectricity
挠曲电|挠曲电效应|flexoelectric|flexoelectricity
介电|dielectric|dielectrics
钙钛矿|perovskite|perovskites
卤化物钙钛矿|halide perovskite|halide perovskites
机器学习势|机器学习力场|machine learning potential|machine learning potentials|machine learning force field|MLIP|MLIPs|MLFF
声子|phonon|phonons
晶格热导率|lattice thermal conductivity|lattice thermal conductivities
热导率|thermal conductivity|thermal conductivities
玻恩有效电荷|Born有效电荷|Born effective charge|Born effective charges|BEC
分子动力学|molecular dynamics
非谐性|anharmonicity|anharmonic
模拟|simulation|simulations
带隙|band gap|band gaps|bandgap
应变|strain|strained
交错磁|altermagnetism|altermagnets|altermagnet
手性|chirality|chiral
高通量|high throughput
第一性原理|first principles|ab initio
密度泛函理论|density functional theory|DFT
"""
ALIASES = {term.casefold():line.split('|') for line in GLOSSARY.strip().splitlines() for term in line.split('|')}
CHINESE = sorted([k for k in ALIASES if re.fullmatch('[一-鿿]+',k)],key=len,reverse=True)


def normalized(s):
    return unicodedata.normalize('NFKC',s).translate(DASH).strip()


def split_known(token):
    rest = token
    terms = []
    while rest:
        match = next((k for k in CHINESE if rest.startswith(k)),None)
        if not match:
            return [token]
        terms.append(match)
        rest = rest[len(match):]
    return terms


def parse(query, expand=True):
    s = normalized(query).replace('“','"').replace('”','"')
    if expand and s.casefold() in ALIASES and any("\u3400"<=x<="\u9fff" for x in s):
        return [ALIASES[s.casefold()]]
    groups = []
    for quoted,word in re.findall(r'"([^"]+)"|([^\s"]+)',s):
        if quoted or not expand:
            groups.append([quoted or word])
        else:
            for token in split_known(word):
                groups.append(ALIASES.get(token.casefold(),[token]))
    return groups


def phrase(s):
    # Neither literal input nor model output may introduce FTS operators.
    return '"' + clean(s).replace('"','""') + '"'


def expressions(groups):
    parts = []
    for group in groups[:12]:
        opts = list(dict.fromkeys(phrase(t) for t in group[:8] if re.search(r'[^\W_]',t)))
        if opts:
            parts.append('('+' OR '.join(opts)+')')
    return parts


def generation():
    items = []
    for f in (DB,DB.with_name(DB.name+'-wal'),VECTORS):
        try:
            st = f.stat()
            items.append((st.st_mtime_ns,st.st_size))
        except FileNotFoundError:
            items.append((0,0))
    return tuple(items)


def status():
    if not DB.exists():
        return dict(indexed=0,pages=0,errors=0,ocr=0,scans=0,topics=False)
    with database() as db:
        rows = list(db.execute("SELECT error,pages,recognized,scans FROM docs"))
        errors=sum(bool(e) for e,_,_,_ in rows)
        row=(len(rows)-errors,sum(r[1] for r in rows),errors,
             sum(len(json.loads(r[2])) for r in rows),sum(len(json.loads(r[3])) for r in rows))
        return dict(zip(('indexed','pages','errors','ocr','scans'),row),topics=VECTORS.exists())


@lru_cache(maxsize=2)
def mapping(version):
    with database() as db:
        return {n:(pid,doc,si,set(json.loads(scans))) for n,pid,doc,si,scans in db.execute(
            "SELECT n,paper,doc,si,recognized FROM docs WHERE error=''")}


def scan(db, expr, docs, si, refs):
    best = {}
    for row,rank in db.execute('SELECT rowid,rank FROM pages WHERE pages MATCH ?', (expr,)):
        if not refs and row&1:
            continue
        n = row//STRIDE
        info = docs.get(n)
        if not info or (not si and info[2]):
            continue
        score = -rank * (.79 if info[2] else 1) * (.43 if row&1 else 1)
        if n not in best or best[n][0]<score:
            best[n] = (score,row)
    return best


def search_pages(db, groups, docs, si, refs):
    parts = expressions(groups)
    if not parts:
        return {}
    phrase_all = ' AND '.join(parts)
    by_doc = scan(db,phrase_all,docs,si,refs)
    hits = {n:(s,[(r,phrase_all)]) for n,(s,r) in by_doc.items()}
    # Match terms in different pages of the same PDF, ranked after co-occurrences.
    if 2<=len(parts)<=5:
        common = None
        for expr in parts:
            # Ranking all single-term hits is costly for frequent terms. Walk postings
            # and retain one evidence location per term only for unmatched documents.
            one = {}
            for (row,) in db.execute('SELECT rowid FROM pages WHERE pages MATCH ?', (expr,)):
                if not refs and row&1:
                    continue
                n = row//STRIDE
                if n in one or n in hits or (common is not None and n not in common):
                    continue
                info = docs.get(n)
                if not info or (not si and info[2]):
                    continue
                one[n] = ([] if common is None else common[n])+[(row,expr)]
            common = one
            if not common:
                break
        for n,rows in common.items():
            hits[n] = (.0000001,rows)
    by_paper = {}
    for n,(score,rows) in hits.items():
        pid,doc,role,ocr = docs[n]
        if pid not in by_paper or by_paper[pid][0]<score:
            by_paper[pid] = (score,doc,role,ocr,rows)
    return by_paper


def snippet(db,row,expr):
    rec = db.execute("""SELECT snippet(pages,0,char(2),char(3),'…',32) FROM pages
                         WHERE rowid=? AND pages MATCH ?""",(row,expr)).fetchone()
    if not rec:
        return ''
    return re.sub(r'(?<=[\u3400-\u9fff]) (?=[\u3400-\u9fff])','',rec[0])[:800]


class Search:
    def __init__(self):
        self.lock = threading.RLock()
        self.cache = OrderedDict()
        self.slots = threading.BoundedSemaphore(3)

    def find(self,req,groups=None):
        q = req.get('q')
        if not isinstance(q,str) or not 0<len(q.strip())<=360 or '\x00' in q:
            raise ValueError('请输入 1 至 360 个字符。')
        groups = groups or parse(q,req.get('expand',True))
        if len(groups)>12:
            raise ValueError('全文检索最多 12 组词，长问题可用 AI 智能搜索。')
        started = time.monotonic()
        version = generation()
        si,refs,topics = (bool(req.get(k)) for k in ('si','refs','topics'))
        key = (version,tuple(map(tuple,groups)),si,refs,topics,q)
        with self.lock:
            if key in self.cache:
                self.cache.move_to_end(key)
                return dict(self.cache[key][0], cached=True)
        with self.slots, database() as db:
            docs = mapping(version)
            deadline = time.monotonic()+8
            db.set_progress_handler(lambda:time.monotonic()>deadline,5000)
            hits = search_pages(db,groups,docs,si,refs)
            links = {}
            if topics:
                try:
                    links = related(q+' '+' '.join(t for group in groups for t in group))
                except sqlite3.Error:
                    pass
        result = dict(key=secrets.token_hex(12),matches={pid:round(h[0],7) for pid,h in hits.items()},
                      groups=groups,topics=links,indexed=len(docs),ms=round(1000*(time.monotonic()-started)))
        with self.lock:
            self.cache[key] = result,hits
            while len(self.cache)>18:
                self.cache.popitem(last=False)
        return result

    def evidence(self,req):
        ids = req.get('ids')
        if not isinstance(ids,list) or len(ids)>100 or any(not isinstance(i,str) for i in ids):
            raise ValueError('无效的检索范围。')
        with self.lock:
            hits = next((h for r,h in self.cache.values() if r['key']==req.get('key')),None)
        if hits is None:
            raise ValueError('请重新搜索以刷新原文片段。')
        out = {}
        with database() as db:
            for pid in ids:
                if pid not in hits:
                    continue
                _,doc,si,ocr,rows = hits[pid]
                out[pid] = []
                for row,expr in rows:
                    page = row%STRIDE//2
                    excerpt = snippet(db,row,expr)
                    if excerpt:
                        out[pid].append(dict(doc=doc,page=page,si=bool(si),ocr=page in ocr,
                                             refs=bool(row&1),text=excerpt))
        return out
