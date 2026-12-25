"""Incremental local page index. The catalogue is authoritative, the DB is disposable."""
import contextlib
import json
import os
import re
import sqlite3
import time
import unicodedata
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED

from .search_paths import ROOT, CATALOG, DATA

DB = DATA / "fulltext.sqlite3"
STRIDE = 1_000_000  # rowid = document number, 1-based page, reference bit
CJK = re.compile(r'[\u3400-\u9fff]')
REF = re.compile(r'(?im)^\s*(?:[0-9IVX.]+\s+)?(?:references(?: and notes)?|bibliography|literature cited|参考文献|引用文献|references cited)\s*[:.]?\s*$')
RESUME = re.compile(r'(?im)^\s*(?:supplementary (?:information|materials?)|supporting information|appendix [A-Z]|methods|extended data|acknowledg(?:e)?ments?|author contributions|data availability)\s*[:.]?\s*$')
SPACE = re.compile(r'\s+')
BREAK = re.compile(r'(?<=[a-z])[-‐]\s*\n\s*(?=[a-z])')
DASH = str.maketrans('−‐‑–—', '-----')
ENGINE = None


def clean(s):
    s = unicodedata.normalize('NFKC', s.replace('\x00', ' ').replace('\u00ad', ''))
    s = BREAK.sub('', s)
    if CJK.search(s):
        s = CJK.sub(r' \g<0> ', s)
    return SPACE.sub(' ', s).strip()


NUMBERED = re.compile(r'(?<!\w)(?:\[(\d{1,3})\]|\((\d{1,3})\)|(\d{1,3})\.)\s*(?=[A-ZÀ-Ž][a-zÀ-ž.\-])')
YEAR = re.compile(r'\b(?:19|20)\d\d\b')
INITIAL = re.compile(r'\b[A-Z]\.')


def citation_start(text):
    """Recognize dense numbered bibliographies without an explicit heading."""
    if len(text)<150 or (text.count('[')<3 and text.count('(')<3 and text.count('.')<18):
        return None
    if len(YEAR.findall(text))<3 or len(INITIAL.findall(text))<6:
        return None
    marks = [(int(m[1] or m[2] or m[3]),m.start()) for m in NUMBERED.finditer(text)]
    for i in range(len(marks)-2):
        a,begin = marks[i]
        b,middle = marks[i+1]
        c,end = marks[i+2]
        if a+1==b==c-1 and 28<=middle-begin<850 and 28<=end-middle<850:
            tail = text[begin:]
            if len(YEAR.findall(tail))>=3 and len(INITIAL.findall(tail))>=6:
                return begin
    return None


def split_sections(raw, references):
    # Keep mixed pages searchable up to the heading; allow SI after references.
    pieces = [[], []]
    pos = 0
    for match in sorted([*REF.finditer(raw), *RESUME.finditer(raw)], key=lambda m:m.start()):
        pieces[int(references)].append(raw[pos:match.start()])
        references = match.re == REF
        pos = match.start()
    pieces[int(references)].append(raw[pos:])
    main,refs = [clean('\n'.join(part)) for part in pieces]
    if not refs:
        split = citation_start(main)
        if split is not None:
            main,refs = main[:split].rstrip(),main[split:]
    return [main,refs], references


def optical_text(page):
    global ENGINE
    if ENGINE is None:
        from rapidocr_onnxruntime import RapidOCR
        ENGINE = RapidOCR(use_angle_cls=False, intra_op_num_threads=1, inter_op_num_threads=1)
    scale = min(1.75, 1550 / max(page.get_size()))
    with contextlib.closing(page.render(scale=scale)) as bitmap:
        result, _ = ENGINE(bitmap.to_numpy())
    return '\n'.join(row[1] for row in result or [])


def extract(task):
    import pypdfium2 as pdfium
    docid, relative, stamp, ocr, root = task
    rows, scans, recognized = [], [], []
    try:
        path = (root / relative).resolve()
        if not path.is_relative_to(root) or path.suffix.lower() != '.pdf':
            raise ValueError('Invalid document path')
        with contextlib.closing(pdfium.PdfDocument(path)) as pdf:
            if not 0 < len(pdf) < STRIDE // 2:
                raise ValueError('Unreadable PDF')
            refs = False
            count = len(pdf)
            for i in range(1,count+1):
                with contextlib.closing(pdf[i-1]) as page:
                    with contextlib.closing(page.get_textpage()) as layer:
                        raw = layer.get_text_bounded().replace('\r\n','\n')
                    if len(raw.strip()) < 100:
                        scans.append(i)
                        if ocr:
                            try:
                                extra = optical_text(page)
                                if extra.strip():
                                    raw += '\n' + extra
                                    recognized.append(i)
                            except (RuntimeError, ValueError, OSError):
                                pass
                parts, refs = split_sections(raw, refs)
                rows.extend((i * 2 + k, text) for k, text in enumerate(parts) if text)
        if file_stamp(path) != stamp:
            raise ValueError('File changed')
        return docid, stamp, rows, count, scans, recognized, ''
    except Exception as e:
        return docid, stamp, [], 0, [], [], type(e).__name__


def file_stamp(path):
    st = path.stat()
    return f'{st.st_size}:{st.st_mtime_ns}'


@contextlib.contextmanager
def database(path=DB, write=False):
    with contextlib.closing(sqlite3.connect(path if write else path.as_uri()+'?mode=ro',
                                           uri=not write, timeout=6)) as con:
        con.execute("PRAGMA temp_store=MEMORY")
        con.execute("PRAGMA cache_size=-32000")
        if write:
            con.execute('PRAGMA journal_mode=WAL')
            con.execute('PRAGMA synchronous=NORMAL')
            con.executescript("""
                CREATE TABLE IF NOT EXISTS docs(
                    n INTEGER PRIMARY KEY AUTOINCREMENT, doc TEXT UNIQUE, paper TEXT, si INTEGER,
                    stamp TEXT, pages INTEGER, scans TEXT, recognized TEXT, error TEXT);
                CREATE VIRTUAL TABLE IF NOT EXISTS pages USING fts5(body, tokenize='unicode61 remove_diacritics 2');
            """)
        yield con


def remove_pages(con, n):
    con.execute("DELETE FROM pages WHERE rowid BETWEEN ? AND ?", (n*STRIDE, (n+1)*STRIDE-1))


def process(tasks, workers):
    if not tasks:
        return
    if len(tasks) <= 2:
        yield from map(extract, tasks)
        return
    with ProcessPoolExecutor(max_workers=workers) as pool:
        jobs, it = set(), iter(tasks)
        while True:
            while len(jobs) < workers * 2:
                task = next(it, None)
                if task is None:
                    break
                jobs.add(pool.submit(extract, task))
            if not jobs:
                return
            done, jobs = wait(jobs, return_when=FIRST_COMPLETED)
            for job in done:
                yield job.result()


def build(ocr=False, report=print, workers=None, force=False):
    start = time.monotonic()
    catalog = json.loads(CATALOG.read_text(encoding='utf8'))
    wanted = {d['id']:(p['id'], int(d.get('role')=='si'), d['path'])
              for p in catalog for d in p['docs'] if not d.get('missing')}
    del catalog
    with database(write=True) as con:
        known = {r[0]:r[1:] for r in con.execute('SELECT doc,n,stamp,paper,si,error,scans,recognized FROM docs')}
        todo, missing = [], set()
        for doc, (paper, si, rel) in wanted.items():
            try:
                stamp = file_stamp(ROOT / rel)
            except OSError:
                missing.add(doc)
                continue
            if doc in known and not force:
                n, prev, parent, role, error, scans, recognized = known[doc]
                if stamp == prev and not error and not (ocr and scans != recognized):
                    if (parent,role) != (paper,si):
                        con.execute("UPDATE docs SET paper=?,si=? WHERE n=?", (paper,si,n))
                    continue
            todo.append((doc, rel, stamp, ocr, ROOT))
        if ocr:
            todo.sort(key=lambda t: -len(json.loads(known[t[0]][5])) if t[0] in known else 0)
        for doc in (known.keys() - wanted.keys()) | (known.keys() & missing):
            remove_pages(con, known[doc][0])
            con.execute("DELETE FROM docs WHERE doc=?", (doc,))
        con.commit()
        report(f'PDF {len(wanted)} | queue {len(todo)} | missing {len(missing)}')
        workers = workers or min(3 if not ocr else 1, max(1, (os.cpu_count() or 2)//2))
        if len(todo) < workers:
            workers = max(len(todo),1)
        batch = []
        for i, result in enumerate(process(todo, workers), 1):
            batch.append(result)
            if len(batch)<(1 if ocr else 24) and i!=len(todo):
                continue
            with con:
                for doc, stamp, rows, count, scans, recognized, error in batch:
                    if doc in known:
                        old = known[doc]
                        if stamp==old[1] and not old[4] and (error or not set(json.loads(old[6])).issubset(recognized)):
                            continue
                        remove_pages(con, known[doc][0])
                        con.execute("DELETE FROM docs WHERE doc=?", (doc,))
                    cursor = con.execute("INSERT INTO docs(doc,paper,si,stamp,pages,scans,recognized,error) VALUES(?,?,?,?,?,?,?,?)",
                                         (doc,*wanted[doc][:2],stamp,count,json.dumps(scans),json.dumps(recognized),error))
                    base = cursor.lastrowid * STRIDE
                    con.executemany("INSERT INTO pages(rowid,body) VALUES(?,?)",
                                    ((base + off, text) for off,text in rows))
            batch.clear()
            if i % 240 == 0 or i==len(todo):
                report(f'{i}/{len(todo)} | {time.monotonic()-start:.1f}s')
        report(str(con.execute("SELECT count(*),sum(pages),sum(error!=''),sum(scans!=recognized) FROM docs").fetchone()))


def run(ocr=False, force=False, workers=None):
    from importlib.util import find_spec
    if not find_spec('pypdfium2'):
        raise ValueError("Install the PDF reader with python -m pip install -r requirements-search.txt")
    if ocr and not find_spec('rapidocr_onnxruntime'):
        raise ValueError("Install rapidocr-onnxruntime for OCR.")
    with (DATA/'fulltext.lock').open('a+b') as lock:
        if not lock.tell():
            lock.write(b'0')
            lock.flush()
        lock.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return
        build(ocr=ocr, workers=workers, force=force)
        from .topic_vectors import build_vectors
        build_vectors()
