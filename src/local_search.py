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
    from . import page_index, pdf_recycle, query_language as language
    from .search_paths import CATALOG
    from .fulltext_index import database, DB, STRIDE, clean
    from .topic_vectors import related, VECTORS
else:
    import page_index
    import pdf_recycle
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
位移电流|shift current
畴壁|domain wall|domain walls
太赫兹|terahertz|THz
激子|exciton|excitonic|excitons
压电|piezoelectric|piezoelectricity
挠曲电|挠曲电效应|flexoelectric|flexoelectricity
介电|dielectric|dielectrics
钙钛矿|perovskite|perovskites
卤化物钙钛矿|halide perovskite|halide perovskites
声子|phonon|phonons
晶格热导率|lattice thermal conductivity|lattice thermal conductivities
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
钌酸锶|SrRuO3|strontium ruthenate
钛酸锶钡|barium strontium titanate
声子谱|声子色散|phonon spectrum|phonon dispersion|phonon dispersions
虚频|imaginary frequency|imaginary frequencies|unstable phonon
软模|soft mode|soft modes|soft phonon
冻结声子|frozen phonon|frozen phonons
力常数|force constants|force constant
氧八面体转动|八面体旋转|octahedral rotations|octahedral rotation
自旋轨道耦合|spin orbit coupling|spin orbital coupling|SOC
反铁磁|antiferromagnetic|antiferromagnetism|AFM
铁磁|ferromagnetic|ferromagnetism|FM
非共线磁性|noncollinear magnetism|non collinear magnetism
第一性原理分子动力学|从头算分子动力学|ab initio molecular dynamics|AIMD
平面波截断能|截断能|energy cutoff|cutoff energy|cut off energy|plane wave cutoff|ENCUT
k点网格|k 点网格|k-point mesh|k point grid|k mesh|Monkhorst Pack
交换关联泛函|exchange correlation functional|exchange correlation functionals
动力学稳定性|dynamical stability|dynamically stable
机器学习势函数|机器学习原子间势|machine learning interatomic potential|machine learning interatomic potentials|machine learned interatomic potentials|machine learning potential|machine learning potentials|machine learned potential|machine learned potentials|machine learning force field|machine learning force fields|MLIP|MLIPs|MLFF|机器学习力场|机器学习势
深度势能|深度势|Deep Potential|DeepMD|DeePMD|DeepMD-kit
神经演化势|neuroevolution potential|NEP
图神经网络|graph neural network|graph neural networks|GNN
主动学习|active learning
训练集|training set|training dataset|training data
声子玻尔兹曼输运方程|phonon Boltzmann transport equation|phonon BTE
热导率|热导|thermal conductivity|thermal conductivities
相变温度|phase transition temperature
极化翻转能垒|polarization switching barrier|polarisation switching barrier
弹性常数|elastic constants|elastic constant
应力张量|stress tensor
晶格参数|lattice parameter|lattice parameters|lattice constant|lattice constants
高通量筛选|high throughput screening
缺陷形成能|defect formation energy|defect formation energies
氧空位|oxygen vacancy|oxygen vacancies
"""
normalized = language.normalize
ALIASES = {normalized(term).casefold():line.split('|') for line in GLOSSARY.strip().splitlines()
           for term in line.split('|')}
CHINESE = sorted([k for k in ALIASES if re.fullmatch('[一-鿿]+',k)],key=len,reverse=True)
ATOM = re.compile(r'[A-Z][a-z]?\d*')
TEXT_FIELDS = {"", "si", "body", "fulltext", "table", "formula"}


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
        yield re.sub(r"(?<=[a-z])(?=[A-Z])"," ",s)
        yield re.sub(r"(?<=[0-9])(?=[A-Z])"," ",s)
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


def recycled():
    return pdf_recycle.stored(DB.parent)


def generation():
    items = []
    extra = DB.with_name(page_index.NAME)
    for f in (DB,DB.with_name(DB.name+'-wal'),VECTORS,extra,extra.with_name(extra.name+'-wal')):
        try:
            st = f.stat()
            items.append((st.st_mtime_ns,st.st_size))
        except FileNotFoundError:
            items.append((0,0))
    return (*items, recycled())


def status():
    if not DB.exists():
        return dict(indexed=0,pages=0,errors=0,ocr=0,scans=0,topics=False)
    with database() as db:
        result=dict(indexed=0,pages=0,errors=0,ocr=0,scans=0,pending=0,pendingSI=0,topics=VECTORS.exists())
        excluded = recycled()
        for doc,err,n,recognized,scans,si in db.execute("SELECT doc,error,pages,recognized,scans,si FROM docs"):
            if doc in excluded:
                continue
            if err:
                result["errors"]+=1
                continue
            done,found=set(json.loads(recognized)),set(json.loads(scans))
            result["indexed"]+=1
            result["pages"]+=n
            result["ocr"]+=len(done)
            result["scans"]+=len(found)
            result["pendingSI" if si else "pending"]+=len(found-done)
        return result


@lru_cache(maxsize=2)
def mapping(version, excluded=frozenset()):
    with database() as db:
        return {n:(pid,doc,si,set(json.loads(scans))) for n,pid,doc,si,scans in db.execute(
            "SELECT n,paper,doc,si,recognized FROM docs WHERE error=''") if doc not in excluded}


def postings(db,leaves,positive,docs,si,refs,sets,extra=None):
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
        def rows():
            if field not in ("table","formula"):
                for rid,rank in db.execute("SELECT rowid,rank FROM pages WHERE pages MATCH ?",(expr[0],)):
                    yield rid,rank,None
            if extra is not None:
                column = {"table":"tbl","formula":"math"}.get(field,"body")
                query = column+" : "+expr[0]
                sql = """SELECT d.n,e.page,e.ref,e.engine,e.id,enhanced_text.rank
                         FROM enhanced_db.enhanced_text
                         JOIN enhanced_db.enhanced e ON e.id=enhanced_text.rowid
                         JOIN main.docs d ON d.doc=e.doc AND d.stamp=e.stamp
                         WHERE enhanced_text MATCH ? AND e.page BETWEEN 1 AND d.pages ORDER BY e.id"""
                for n,page,ref,engine,key,rank in db.execute(sql,(query,)):
                    yield n*STRIDE+page*2+ref,rank,(engine,key,query)
        for row,rank,source in rows():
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
            if mask & (1<<i):
                continue
            if source:
                extra.setdefault(row,{})[i]=source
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


def ranked_hits(db,leaves,positive,docs,by_paper,exprs,matched,extra=None):
    active=[i for i in exprs if i in positive]
    fields={leaves[i][0] for i in active}
    can_use_near=not fields.intersection({"table","formula"}) and not {"body","si"}.issubset(fields)
    near=nearby(db,[leaves[i][1] for i in active]) if matched and can_use_near else set()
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
            if extra and row in extra:
                sources=extra[row]
                native=[exprs[i] for i in active if (1<<i)&bits and i not in sources]
                item=(row,(" AND ".join(native),list(sources.values())))
            else:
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


# Some scientific PDFs contain STX/ETX as glyph codes. Only the FTS-generated
# delimiters may become UI highlight markers, even when rendering a short snippet.
HIT_START = "\ufdd0shanhai+\ufdd1"
HIT_END = "\ufdd0shanhai-\ufdd1"


def marked(text):
    text=text.replace("\x02"," ").replace("\x03"," ")
    return text.replace(HIT_START,"\x02").replace(HIT_END,"\x03")


def passages(text):
    """Return nearby context for different phrases, even if far apart on the same page."""
    text=re.sub(r'(?<=[\u3400-\u9fff]) (?=[\u3400-\u9fff])','',text)
    windows=[]
    terms=set()
    for match in re.finditer(r"\x02([^\x03]+)\x03",text):
        term=match[1].casefold()
        if term in terms:
            continue
        terms.add(term)
        a,b=max(0,match.start()-70),min(len(text),match.end()+78)
        # Do not cut off another highlighted phrase at the edge.
        if text.rfind("\x02",0,a)>text.rfind("\x03",0,a):
            a=text.rfind("\x02",0,a)
        if text.rfind("\x02",0,b)>text.rfind("\x03",0,b):
            b=max(b,text.find("\x03",b)+1)
        if windows and a<=windows[-1][1]+8:
            windows[-1][1]=b
        else:
            windows.append([a,b])
        if len(terms)>=12:
            break
    if not windows:
        return text[:800]
    return (("…" if windows[0][0] else "")+" … ".join(text[a:b].strip() for a,b in windows)
            +("…" if windows[-1][1]<len(text) else ""))[:1800]


def snippet(db,row,expr):
    if ") AND (" in expr:
        rec=db.execute("""SELECT highlight(pages,0,?,?) FROM pages
                          WHERE rowid=? AND pages MATCH ?""",(HIT_START,HIT_END,row,expr)).fetchone()
        return passages(marked(rec[0])) if rec else ""
    rec = db.execute("""SELECT snippet(pages,0,?,?,'…',32) FROM pages
                         WHERE rowid=? AND pages MATCH ?""",(HIT_START,HIT_END,row,expr)).fetchone()
    if not rec:
        return ''
    return re.sub(r'(?<=[\u3400-\u9fff]) (?=[\u3400-\u9fff])','',marked(rec[0]))[:800]


def evidence_text(db,row,expr):
    if isinstance(expr,str):
        return snippet(db,row,expr),[]
    native,sources=expr
    items=[snippet(db,row,native)] if native else []
    engines=[]
    seen={}
    for engine,key,query in sources:
        # A table and a formula on the same page may be far apart. Show both.
        column={"body":0,"tbl":1,"math":2}[query.split(" ",1)[0]]
        seen.setdefault((engine,key,column),[]).append(query)
    for (engine,key,column),queries in seen.items():
        match=db.execute("""SELECT highlight(enhanced_text,?,?,?)
            FROM enhanced_db.enhanced_text
            JOIN enhanced_db.enhanced e ON e.id=enhanced_text.rowid
            JOIN main.docs d ON e.doc=d.doc AND e.stamp=d.stamp
            WHERE enhanced_text.rowid=? AND d.n=? AND e.page=? AND e.ref=? AND enhanced_text MATCH ?""",
            (column,HIT_START,HIT_END,key,row//STRIDE,row%STRIDE//2,row&1," AND ".join(queries))).fetchone()
        if not match:
            raise ValueError("增强页已变化，请重新搜索以查看原文。")
        if match and match[0]:
            items.append(passages(marked(match[0])))
            engines.append(page_index.engines.LABELS.get(engine,"OCR"))
    return " … ".join(s for s in items if s),list(dict.fromkeys(engines))


class Search:
    def __init__(self):
        self.lock = threading.RLock()
        self.cache = OrderedDict()
        self.slots = threading.BoundedSemaphore(3)

        self.catalog_lock = threading.Lock()

    def warm(self):
        # Warm the in-memory catalogue without running PDF extraction or AI calls.
        try:
            with self.catalog_lock:
                language.records(CATALOG,language.version(CATALOG))
        except (OSError,ValueError,KeyError,sqlite3.Error):
            pass  # Retry on demand so the reader can report any error.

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
        same_page=req.get("samePage") is True and not metadata_only
        use_extra=req.get("enhanced",True) is not False and not metadata_only
        authoritative=metadata_only or plan.advanced
        revision=language.version(CATALOG)
        version=generation() if not metadata_only else ()
        key=(version,revision,tuple((f,tuple(g)) for f,g in plan.leaves),
             si,refs,topics,q,metadata_only,plan.advanced,same_page,use_extra)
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
            extra=None
            extra_warning=False
            combined=set()
            needs_text=any(f in TEXT_FIELDS for f,_ in plan.leaves)
            if not metadata_only and needs_text:
                with database() as db:
                    docs=mapping(version[:2],version[-1])
                    if not universe:
                        universe={row[0] for row in docs.values()}
                    deadline=time.monotonic()+8
                    db.set_progress_handler(lambda:time.monotonic()>deadline,5000)
                    if use_extra:
                        try:
                            if page_index.attach(db,DB.parent):
                                extra={}
                        except (sqlite3.Error,OSError,ValueError):
                            # Failure of an optional index must not hide native hits.
                            extra_warning=True
                    # Separate sets prevent a single-leaf plan from mutating metadata hits.
                    sets=[set(s) for s in sets]
                    postings_by_paper,exprs=postings(db,plan.leaves,plan.positive,docs,si,refs,sets,extra)
                    matched=plan.evaluate(universe,sets)
                    if same_page:
                        # Test the original boolean tree per physical page. Negative predicates
                        # remain paper-wide. Explicit metadata predicates keep their scope.
                        active=plan.positive.intersection(exprs)
                        if active:
                            qualifies=lru_cache(maxsize=4096)(plan.accepts)
                            scopes=[(1<<i,vals) for i,vals in enumerate(sets) if i not in active]
                            matched={pid for pid in matched if pid in postings_by_paper}
                            for pid in tuple(matched):
                                pages=postings_by_paper[pid]
                                fixed=sum(bit for bit,values in scopes if pid in values)
                                valid={row:pair for row,pair in pages.items() if qualifies(fixed|pair[0])}
                                if valid:
                                    postings_by_paper[pid]=valid
                                else:
                                    matched.remove(pid)
                            authoritative=True
                    if catalog:
                        matched &= universe
                    hits=ranked_hits(db,plan.leaves,plan.positive,docs,postings_by_paper,exprs,matched,extra)
                    if not plan.advanced and not same_page and len(groups)>1:
                        all_bits=(1<<len(groups))-1
                        for pid in hits.keys()-metadata:
                            mask=0
                            for bits,_ in postings_by_paper[pid].values():
                                mask|=bits
                            if mask!=all_bits:
                                combined.add(pid)
                    if topics and not authoritative:
                        try:
                            links=related(q+' '+' '.join(t for group in groups for t in group))
                        except sqlite3.Error:
                            pass
            else:
                matched=metadata
                if not metadata_only:
                    docs=mapping(version[:2],version[-1])
            if authoritative:
                metadata=matched-hits.keys()
        matches={pid:round(h[0]*(.7 if pid in combined else 1),7) for pid,h in hits.items()}
        boosts={}
        if not plan.advanced and groups and not same_page:
            needle=language.fold(q).strip('"')
            title_terms=tuple(dict.fromkeys(language.fold(v) for v in groups[0]))
            for pid in metadata|hits.keys():
                record=catalog.get(pid,{})
                titles=record.get("title","").splitlines()
                if needle and (needle==record.get("doi") or needle in titles):
                    boosts[pid]=50
                elif needle and any(needle in title for title in titles):
                    boosts[pid]=16
                elif any(v in t for v in title_terms for t in titles):
                    boosts[pid]=6
        if authoritative:
            matches.update((pid,0.) for pid in metadata)
        result=dict(key=secrets.token_hex(12),matches=matches,
                    authoritative=authoritative,metadata=sorted(metadata),
                    hitCounts={pid:len(h[4]) for pid,h in hits.items()},
                    groups=groups,topics=links,indexed=len(docs),combined=sorted(combined),boosts=boosts,
                    enhanced=extra is not None, enhancedWarning=extra_warning, samePage=same_page,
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
        excluded=recycled()
        out={}
        if not any(pid in hits for pid in ids):
            return out
        with database() as db:
            if any(not isinstance(expr,str) for pid in ids if pid in hits for _,expr in hits[pid][4][offset:offset+limit]):
                if not page_index.attach(db,DB.parent):
                    raise ValueError("增强索引已更新，请重新搜索。")
            for pid in ids:
                if pid not in hits:
                    continue
                out[pid]=[]
                for row,expr in hits[pid][4][offset:offset+limit]:
                    _,doc,si,ocr=docs[row//STRIDE]
                    if doc in excluded:
                        continue
                    page=row%STRIDE//2
                    excerpt,engines=evidence_text(db,row,expr)
                    if excerpt:
                        out[pid].append(dict(doc=doc,page=page,si=bool(si),ocr=bool(engines) or page in ocr,engines=engines,
                                             refs=bool(row&1),text=excerpt))
        return out
