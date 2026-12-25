"""Query the local PDF index. All MATCH expressions are built from quoted terms."""
from collections import OrderedDict
from functools import lru_cache
import json
import re
import secrets
import sqlite3
import threading
import time
from itertools import product
from math import prod

if __package__:
    from . import query_language as language
    from .search_paths import CATALOG
    from .fulltext_index import database, DB, STRIDE, clean
    from .topic_vectors import related, VECTORS
else:
    import query_language as language
    from library_paths import CATALOG
    from fulltext_index import database, DB, STRIDE, clean
    from topic_vectors import related, VECTORS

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
钛酸锶|SrTiO3|strontium titanate|STO
铌酸锂|LiNbO3|lithium niobate
锆钛酸铅|lead zirconate titanate|PZT
氧化铪|HfO2|hafnium oxide|hafnia
氮化铝|AlN|aluminum nitride|aluminium nitride
氮化镓|GaN|gallium nitride
氮化物|nitride|nitrides
氮化物钙钛矿|nitride perovskite|nitride perovskites
反钙钛矿|antiperovskite|antiperovskites|anti-perovskite
双钙钛矿|double perovskite|double perovskites
极化|polarization|polarisation
压电响应|piezoelectric response
畴翻转|domain switching|domain reversal
拉伸应变|tensile strain
应变梯度|strain gradient|strain gradients
光致伸缩|photostriction|photostrictive
热电|thermoelectric|thermoelectrics
晶格动力学|lattice dynamics
分子动力学模拟|molecular dynamics simulations|molecular dynamics simulation
神经网络势|神经网络势函数|neural network potential|neural network potentials|NNP
机器学习原子间势|machine learning interatomic potentials|machine learned interatomic potentials|MLIPs
"""
normalized = language.normalize
ALIASES = {normalized(term).casefold():line.split('|') for line in GLOSSARY.strip().splitlines()
           for term in line.split('|')}
CHINESE = sorted([k for k in ALIASES if re.fullmatch('[一-鿿]+',k)],key=len,reverse=True)
ATOM = re.compile(r'[A-Z][a-z]?\d*')
TEXT_FIELDS = {"", "si", "body", "fulltext"}


@lru_cache(maxsize=8)
def dictionary(glossary):
    if len(glossary)>16000:
        raise ValueError("自定义词典最多 16000 个字符。")
    aliases = ALIASES.copy()
    for number,line in enumerate(glossary.splitlines(),1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        terms=list(dict.fromkeys(normalized(t) for t in line.split("|")))
        if not 2<=len(terms)<=12 or not all(0<len(t)<=90 and re.search(r"[^\W_]",t) for t in terms):
            raise ValueError(f"自定义词典第 {number} 行需要 2–12 个非空同义词，用 | 分隔。")
        for term in terms:
            aliases[term.casefold()]=terms
    chinese=sorted((k for k in aliases if re.fullmatch('[一-鿿]+',k)), key=len,reverse=True)
    return aliases,chinese


def split_known(token,chinese=CHINESE):
    """Segment only fully recognized chained Chinese phrases."""
    rest=token
    terms=[]
    while rest:
        match=next((k for k in chinese if rest.startswith(k)),None)
        if not match:
            return [token]
        terms.append(match)
        rest=rest[len(match):]
    return terms


def variants(s):
    # PDFs frequently separate the subscript, e.g. "BaTiO 3" or "Ba Ti O 3".
    parts=ATOM.findall(s)
    if 1<=len(parts)<=10 and ''.join(parts)==s and any(c.isdigit() for c in s):
        yield ' '.join(parts)
        yield re.sub(r'(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])',' ',s)
        yield re.sub(r'(?<=[A-Za-z])(?=\d)',' ',' '.join(parts))
        yield re.sub(r'(?<=[A-Za-z])(?=\d)',' ',s)


def expansion(expand,glossary):
    if not isinstance(glossary,str):
        raise ValueError("自定义词典应为文本。")
    aliases,chinese=dictionary(glossary)
    def expand_word(word):
        if not expand:
            return [[word]]
        if word.casefold() in aliases:
            chunks=[word]
        else:
            chunks=split_known(word,chinese)
            # A formula and a Chinese property may have been entered without spaces.
            mixed=re.fullmatch(r'([A-Za-z][A-Za-z0-9]*)([一-鿿]+)',word)
            if mixed and (mixed[1].casefold() in aliases or any(variants(mixed[1]))):
                chunks=[mixed[1],*split_known(mixed[2],chinese)]
        groups=[]
        for chunk in chunks:
            terms=aliases.get(chunk.casefold(),[chunk])
            extra=[v for term in terms for v in variants(term)]
            groups.append(list(dict.fromkeys([*terms,*extra]))[:20])
        return groups
    expand_word.aliases=aliases if expand else {}
    return expand_word


def parse(query,expand=True,glossary=""):
    """Legacy literal group API. Boolean and field syntax is evaluated by Search.find."""
    s=normalized(query).replace('“','"').replace('”','"')
    expand_word=expansion(expand,glossary)
    if s.casefold() in expand_word.aliases:
        return expand_word(s)
    groups=[]
    for quoted,word in re.findall(r'"([^"]+)"|([^\s"]+)',s):
        groups.extend([[quoted]] if quoted else expand_word(word))
    return groups


def phrase(s):
    # Neither literal input nor model output may introduce FTS operators.
    return '"' + clean(s).replace('"','""') + '"'


def options(group):
    return list(dict.fromkeys(phrase(t) for t in group[:20] if re.search(r'[^\W_]',t)))


def expressions(groups):
    return ['('+' OR '.join(opts)+')' for group in groups[:12] if (opts:=options(group))]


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


def postings(db,leaves,positive,docs,si,refs,sets):
    """Evaluate each leaf over paper IDs. A posting retains its original file and page."""
    by_paper={}
    exprs={}
    for i,(field,group) in enumerate(leaves):
        if field not in TEXT_FIELDS:
            continue
        expr=expressions([group])
        if not expr:
            continue
        exprs[i]=expr[0]
        for row,rank in db.execute("SELECT rowid,rank FROM pages WHERE pages MATCH ?",(expr[0],)):
            if row&1 and not refs:
                continue
            info=docs.get(row//STRIDE)
            if not info:
                continue
            pid,doc,supplement,_=info
            if field=="si":
                if not supplement:
                    continue
            elif supplement and (field=="body" or not si):
                continue
            sets[i].add(pid)
            if i not in positive:
                continue
            pages=by_paper.setdefault(pid,{})
            mask,score=pages.get(row,(0,0.))
            weight=(.79 if supplement else 1)*(.43 if row&1 else 1)
            pages[row]=(mask|(1<<i),score-rank*weight)
    return by_paper,exprs


def nearby(db,groups):
    # Existing page indexes collapse whitespace. A compact window is a proxy for
    # a shared passage, not proof of a paragraph boundary. No index rebuild needed.
    if not 2<=len(groups)<=5:
        return set()
    phrases=[options(g) for g in groups]
    if not all(phrases) or prod(map(len,phrases))>64:
        return set()
    expr=" OR ".join('NEAR('+' '.join(parts)+', 38)' for parts in product(*phrases))
    return {row for row, in db.execute("SELECT rowid FROM pages WHERE pages MATCH ?",(expr,))}


def ranked_hits(db,leaves,positive,docs,by_paper,exprs,matched):
    active=[i for i in exprs if i in positive]
    near=nearby(db,[leaves[i][1] for i in active]) if matched else set()
    expressions_for_mask={}
    result={}
    for pid in matched:
        pages=by_paper.get(pid)
        if not pages:
            continue
        by_doc={}
        union=0
        for row,(mask,_) in pages.items():
            n=row//STRIDE
            by_doc[n]=by_doc.get(n,0)|mask
            union|=mask

        # Order the best page first, then cover all other terms and files before
        # repeated hits. This keeps an SI match visible even for long main papers.
        def quality(r):
            mask,score=pages[r]
            return (-mask.bit_count(), r not in near, -score, r)
        ordered=sorted(pages,key=quality)
        first=ordered[0]
        _,doc,supplement,ocr=docs[first//STRIDE]
        mask,weight=pages[first]
        span=0
        if union.bit_count()>1:
            if mask==union:
                span=3 if first in near else 2
            elif union in by_doc.values():
                span=1
        score=span*8 + min(weight,7.9) + min(union.bit_count(),5)*.01
        primary,other_files,other_pages=[],[],[]
        seen=set()
        covered=0
        for row in ordered:
            bits=pages[row][0]
            if bits not in expressions_for_mask:
                expressions_for_mask[bits]=' AND '.join(exprs[i] for i in active if (1<<i)&bits)
            item=(row,expressions_for_mask[bits])
            if bits & ~covered:
                primary.append(item)
            elif row//STRIDE not in seen:
                other_files.append(item)
            else:
                other_pages.append(item)
            covered|=bits
            seen.add(row//STRIDE)
        result[pid]=(score,doc,supplement,ocr,primary+other_files+other_pages)
    return result


def search_pages(db,groups,docs,si,refs):
    """Compatibility entry point for an AND of literal synonym groups."""
    if not groups:
        return {}
    leaves=[("",g) for g in groups[:12]]
    positive=set(range(len(leaves)))
    sets=[set() for _ in leaves]
    by_paper,exprs=postings(db,leaves,positive,docs,si,refs,sets)
    return ranked_hits(db,leaves,positive,docs,by_paper,exprs,set.intersection(*sets))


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

        self.catalog_lock = threading.Lock()

    def find(self,req,groups=None):
        q=req.get('q')
        if not isinstance(q,str) or not 0<len(q.strip())<=360 or '\x00' in q:
            raise ValueError('请输入 1 至 360 个字符。')
        started=time.monotonic()
        glossary=req.get("glossary","")
        plan=language.Plan(q,expansion(req.get("expand",True),glossary),groups)
        groups=[g for _,g in plan.leaves]
        si,refs,topics=(bool(req.get(k)) for k in ('si','refs','topics'))
        metadata_only=bool(req.get("metadataOnly")) or not DB.is_file()
        authoritative=metadata_only or plan.advanced
        revision=language.version(CATALOG)
        version=generation() if not metadata_only else ()
        key=(version,revision,tuple((f,tuple(g)) for f,g in plan.leaves),
             si,refs,topics,q,metadata_only,plan.advanced)
        with self.lock:
            if key in self.cache:
                self.cache.move_to_end(key)
                return dict(self.cache[key][0],cached=True)
        with self.slots:
            # Avoid parsing a large JSON catalogue twice on concurrent first queries.
            with self.catalog_lock:
                catalog=language.records(CATALOG,revision)
            universe=set(catalog)
            sets=[language.metadata(catalog,field,g) if field in ("",) or field not in TEXT_FIELDS
                  else set() for field,g in plan.leaves]
            metadata=plan.evaluate(universe,sets)
            docs,hits,links={},{},{}
            needs_text=any(f in TEXT_FIELDS for f,_ in plan.leaves)
            if not metadata_only and needs_text:
                with database() as db:
                    docs=mapping(version)
                    if not universe:
                        universe={row[0] for row in docs.values()}
                    deadline=time.monotonic()+8
                    db.set_progress_handler(lambda:time.monotonic()>deadline,5000)
                    if not plan.advanced:
                        # Preserve the existing independent metadata and PDF matching.
                        sets=[set() for _ in plan.leaves]
                    postings_by_paper,exprs=postings(db,plan.leaves,plan.positive,docs,si,refs,sets)
                    matched=plan.evaluate(universe,sets)
                    if catalog:
                        matched &= universe
                    hits=ranked_hits(db,plan.leaves,plan.positive,docs,postings_by_paper,exprs,matched)
                    if topics and not authoritative:
                        try:
                            links=related(q+' '+' '.join(t for group in groups for t in group))
                        except sqlite3.Error:
                            pass
            else:
                matched=metadata
                if not metadata_only:
                    docs=mapping(version)
            if authoritative:
                metadata=matched-hits.keys()
        matches={pid:round(h[0],7) for pid,h in hits.items()}
        if authoritative:
            matches.update((pid,0.) for pid in metadata)
        result=dict(key=secrets.token_hex(12),matches=matches,
                    authoritative=authoritative,metadata=sorted(metadata),
                    hitCounts={pid:len(h[4]) for pid,h in hits.items()},
                    groups=groups,topics=links,indexed=len(docs),
                    ms=round(1000*(time.monotonic()-started)))
        with self.lock:
            self.cache[key]=(result,hits,docs)
            # A common word can match hundreds of thousands of pages.
            while len(self.cache)>1 and (len(self.cache)>18 or
                    sum(sum(r["hitCounts"].values()) for r,_,_ in self.cache.values())>250000):
                self.cache.popitem(last=False)
        return result

    def evidence(self,req):
        ids=req.get('ids')
        limit,offset=req.get("limit",5),req.get("offset",0)
        if not isinstance(ids,list) or len(ids)>100 or any(not isinstance(i,str) for i in ids):
            raise ValueError('无效的检索范围。')
        if type(limit)!=int or not 1<=limit<=100 or type(offset)!=int or offset<0:
            raise ValueError("命中页范围无效，请指定 1 至 100 条。")
        with self.lock:
            entry=next(((h,d) for r,h,d in self.cache.values() if r["key"]==req.get("key")),None)
        if entry is None:
            raise ValueError('请重新搜索以刷新原文片段。')
        hits,docs=entry
        out={}
        if not any(pid in hits for pid in ids):
            return out
        with database() as db:
            for pid in ids:
                if pid not in hits:
                    continue
                out[pid]=[]
                for row,expr in hits[pid][4][offset:offset+limit]:
                    _,doc,si,ocr=docs[row//STRIDE]
                    page=row%STRIDE//2
                    excerpt=snippet(db,row,expr)
                    if excerpt:
                        out[pid].append(dict(doc=doc,page=page,si=bool(si),ocr=page in ocr,
                                             refs=bool(row&1),text=excerpt))
        return out
