"""Per-library reading records, virtual projects and reversible paper groups.

The catalogue and PDFs are read-only. A content ID identifies one version. Only a
missing version with an unambiguous replacement receives an automatic alias.
"""
import contextlib
from datetime import datetime, timezone
from difflib import SequenceMatcher
from collections import defaultdict
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import stat
import tempfile
import threading
import time
import unicodedata
from uuid import uuid4


def _json(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _check(ok, message="无效的文献库操作。"):
    if not ok:
        raise ValueError(message)


def _safe(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return path
    _check(not (stat.S_ISLNK(info.st_mode) or
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT),
           "不支持重定向的文献库数据文件。")
    return path


def _load(path, fallback):
    if not _safe(path).is_file():
        return fallback
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _identifier(val):
    _check(isinstance(val, str) and 0 < len(val) <= 150 and
           val not in {"__proto__", "prototype", "constructor"} and "\x00" not in val,
           "无效的标识。")
    return val


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _fold(val):
    return unicodedata.normalize("NFKC", str(val or "")).casefold().strip()


def _key(val):
    return re.sub(r"[\W_]+", "", _fold(val))


_DOI = re.compile(r"10\.\d{4,9}/[-a-z0-9._;()/+:]+", re.I)
_ARXIV = re.compile(r"(?<!\w)(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[a-z-]+)?/\d{7})(?:v\d+)?\b", re.I)
_CHEM = re.compile(r"(?<![a-zA-Z])(?:[A-Z][a-z]?\d*){2,}(?![a-zA-Z])")
_WORD = re.compile(r"[a-z]{4,}|[\u3400-\u9fff]{2,}")
_STOP = set("with from into than this that these those their using materials based through study first principles properties".split())


def _doi(value):
    m = _DOI.search(str(value or ""))
    return m[0].lower().rstrip(".,;") if m else ""


def _strings(values):
    if isinstance(values, str):
        return [values] if values else []
    return [s for s in values if isinstance(s, str)] if isinstance(values, list) else []


def _metadata(row, cache):
    docs = row.get("docs") or row.get("documents") or [row]
    doc = next((d for d in docs if d.get("role", "main") == "main"), docs[0])
    path = _fold(doc.get("path") or doc.get("pdf_path") or row.get("pdf_path")).replace("\\", "/")
    title = unicodedata.normalize("NFKC", row.get("title_en") or row.get("title_zh") or "")
    pub = row.get("publication") or {}
    if not isinstance(pub, dict):
        pub = {}
    source = row.get("journal") or row.get("journal_abbr")
    preprint = _fold(source) in ("arxiv", "biorxiv", "chemrxiv", "medrxiv") or (
        row.get("publication_status") or pub.get("status")) == "preprint"
    doi = _doi(row.get("doi"))
    published = _doi(row.get("publication_doi") or pub.get("doi") or pub.get("published_doi"))
    ax = _ARXIV.search(_fold(row.get("arxiv_id") or (doi[14:] if doi.startswith("10.48550/arxiv.") else "")))
    arxiv = re.sub(r"v\d+$", "", ax[0]) if ax else ""
    citation = row.get("citation") or {}
    if not isinstance(citation, dict):
        citation = {}
    if isinstance(cache, list) and len(cache) > 1 and isinstance(cache[1], dict):
        citation = {**cache[1], **citation}
    authors = _strings(row.get("authors") or citation.get("authors"))
    references = row.get("references") or row.get("reference_dois") or citation.get("references") or []
    if isinstance(references, str):
        references = [references]
    refs = set()
    for ref in references:
        if isinstance(ref, dict):
            ref = ref.get("doi") or ref.get("DOI")
        refs.update(t.lower().rstrip(".,;") for t in _DOI.findall(str(ref)))
    formulas = {m[0] for m in _CHEM.finditer(title)
                if any(c.islower() or c.isdigit() for c in m[0])}
    formulas.update(_strings(row.get("materials")))
    words = set(_WORD.findall(_fold(title))) - _STOP
    return dict(path=path, doi=doi, arxiv=arxiv, published=published, preprint=preprint,
                title=title, key=_key(title), missing=bool(doc.get("missing")),
                tags=set(_strings(row.get("tags"))), materials=formulas, words=words,
                authors={_key(name): name for name in authors if len(_key(name)) > 2}, refs=refs)


def _identities(rows):
    return {pid: [p[k] for k in ("path", "doi", "arxiv", "key")] for pid, p in rows.items()}


def _replacements(rows, previous, aliases):
    """Only consider vanished originals and one-to-one replacements."""
    current = _identities(rows)
    active = {pid for pid in rows if not rows[pid]["missing"]}
    old = {**previous, **current}
    lookups = [defaultdict(set) for _ in range(3)]
    for pid in active:
        for i, value in enumerate(current[pid][:3]):
            if value:
                lookups[i][value].add(pid)
    result = {}
    for pid in old.keys() - active:
        path, doi, ax, title = old[pid]
        known = aliases.get(pid)
        if known in active:
            result[pid] = known
            continue
        strong = lookups[1].get(doi, set()) | lookups[2].get(ax, set())
        options = strong or lookups[0].get(path, set())
        if len(options) != 1:
            continue
        candidate = next(iter(options))
        _, other_doi, other_ax, other_title = current[candidate]
        if (doi and other_doi and doi != other_doi) or (ax and other_ax and ax != other_ax):
            continue
        if not strong and title and other_title and title != other_title:
            continue
        result[pid] = candidate
    return result, old


def _remap(state, aliases):
    def resolve(key):
        return aliases.get(key, key)
    state["aliases"] = aliases
    for old, new in aliases.items():
        if old not in state["records"]:
            continue
        old_item = state["records"].pop(old)
        current = state["records"].get(new, {})
        combined = {**old_item, **current}
        if old_item.get("note") and current.get("note") != old_item["note"]:
            combined["note"] = "\n\n".join(t for t in (current.get("note"), old_item["note"]) if t)
        for k in ("tags", "software"):
            if k in old_item and k in current:
                combined[k] = list(dict.fromkeys(current[k] + old_item[k]))
        state["records"][new] = combined
    for project in state["projects"]:
        project["ids"] = list(dict.fromkeys(map(resolve, project["ids"])))
    versions = {}
    used = set()
    for pid, others in state["versions"].items():
        members = list(dict.fromkeys(resolve(x) for x in [pid, *others] if resolve(x) not in used))
        if len(members) > 1:
            versions[members[0]] = members[1:]
            used.update(members)
    state["versions"] = versions


def _record(data):
    _check(isinstance(data, dict))
    for k, v in data.items():
        if k == "status":
            _check(v in ("read", "reading", "unread"))
        elif k == "starred":
            _check(isinstance(v, bool))
        elif k == "note":
            _check(isinstance(v, str) and len(v) <= 200000, "笔记过长。")
        elif k in ("tags", "software"):
            _check(isinstance(v, list) and len(v) <= 1000 and
                   all(isinstance(s, str) and len(s) <= 512 for s in v))
        elif k in ("created_at", "updated_at", "read_at", "last_opened_at"):
            _check(v is None or isinstance(v, str) and len(v) <= 64)
        else:
            raise ValueError("未知的阅读记录字段。")


def _collection(item, is_project, resolve):
    _check(isinstance(item, dict))
    val = dict(item)
    val["id"] = _identifier(val.get("id") or uuid4().hex)
    name = val.get("name")
    _check(isinstance(name, str) and 0 < len(name.strip()) <= 160, "请提供名称。")
    val["name"] = name.strip()
    if is_project:
        ids = val.get("ids", [])
        _check(isinstance(ids, list) and len(ids) <= 100000)
        val["ids"] = list(dict.fromkeys(resolve(_identifier(x)) for x in ids))
    else:
        _check(isinstance(val.get("q", ""), str) and len(_json(val)) <= 32768, "保存的检索条件过大。")
    return val


def _mutate(state, req, changed):
    def resolve(key):
        return state["aliases"].get(key, key)

    records = req.get("records", {})
    _check(isinstance(records, dict))
    for key, patch in records.items():
        pid = resolve(_identifier(key))
        _record(patch)
        target = state["records"].setdefault(pid, {})
        for field, value in patch.items():
            if field != "updated_at" and target.get(field) != value:
                changed(("record", pid, field))
            target[field] = value
        if not patch.get("updated_at"):
            target["updated_at"] = _now()
    for plural, single, remove in (("projects", "project", "deleteProject"),
                                   ("saved", "savedItem", "deleteSaved")):
        is_project = plural == "projects"
        values = {x["id"]: x for x in state[plural]}
        if plural in req:
            raw = req[plural]
            _check(isinstance(raw, list) and len(raw) <= 5000)
            arr = [_collection(item, is_project, resolve) for item in raw]
            revised = {x["id"]: x for x in arr}
            _check(len(revised) == len(arr), "标识重复。")
            for key in values.keys() | revised.keys():
                if revised.get(key) != values.get(key):
                    changed((plural, key))
            values = revised
        if single in req:
            item = req[single]
            _check(isinstance(item, dict))
            merged = {**values.get(_identifier(item.get("id") or "_"), {}), **item}
            if is_project:
                ids = list(merged.get("ids", []))
                add, discard = merged.pop("addIds", []), merged.pop("removeIds", [])
                _check(isinstance(add, list) and isinstance(discard, list))
                removed = {resolve(_identifier(x)) for x in discard}
                merged["ids"] = [i for i in ids + add if resolve(_identifier(i)) not in removed]
            obj = _collection(merged, is_project, resolve)
            changed((plural, obj["id"]))
            values[obj["id"]] = obj
        if remove in req:
            key = _identifier(req[remove])
            changed((plural, key))
            values.pop(key, None)
        state[plural] = list(values.values())
    if "glossary" in req:
        text = req["glossary"]
        _check(isinstance(text, str) and len(text) <= 100000, "词典过长。")
        changed(("glossary",))
        state["glossary"] = text

def _groups(state, rows, op, req):
    pid = _identifier(req.get("id"))
    groups = state["versions"]
    if op == "unmerge":
        parent = next((k for k, ids in groups.items() if pid == k or pid in ids), None)
        _check(parent, "该文献未合并。")
        del groups[parent]
        return
    ids = req.get("ids", [])
    _check(isinstance(ids, list))
    members = list(dict.fromkeys([pid, *(_identifier(i) for i in ids)]))
    _check(len(members) > 1, "至少选择两个版本。")
    _check(all(i in rows and not rows[i]["missing"] for i in members), "文献不存在或文件已变更。")
    for key, values in list(groups.items()):
        if key in members or any(i in members for i in values):
            members.extend([key, *values])
            del groups[key]
    groups[pid] = list(dict.fromkeys(members))[1:]


def _duplicates(rows, versions):
    """Build candidate pairs in bounded inverted-index buckets, never merge on score."""
    hidden = {x for ids in versions.values() for x in ids}
    buckets = defaultdict(list)
    for pid, p in rows.items():
        if pid in hidden or p["missing"]:
            continue
        for doi in {p["doi"], p["published"]} - {""}:
            buckets["doi", doi].append(pid)
        if p["arxiv"]:
            buckets["ax", p["arxiv"]].append(pid)
        if len(p["key"]) >= 12:
            buckets["key", p["key"]].append(pid)
            # Use several blocks so edits at either end need not disqualify a title.
            for fragment in {p["key"][:12], p["key"][-12:]}:
                buckets["frag", fragment].append(pid)
            for token in sorted(p["words"], key=lambda s: (-len(s), s))[:3]:
                if len(token) >= 7:
                    buckets["term", token].append(pid)
    seen = set()
    result = []
    for (kind, _), ids in buckets.items():
        if len(ids) < 2 or (len(ids) > 18 and kind in ("frag", "term")):
            continue
        for j, right in enumerate(ids[1:], 1):
            for left in (ids[:j] if len(ids) <= 18 else ids[:1]):
                pair = tuple(sorted((left, right)))
                if pair in seen:
                    continue
                seen.add(pair)
                a, b = rows[left], rows[right]
                if ({a["doi"], a["published"]} & {b["doi"], b["published"]}) - {""}:
                    reason, score = "DOI 相同", 1.0
                elif a["arxiv"] and a["arxiv"] == b["arxiv"]:
                    reason, score = "arXiv 编号相同", 1.0
                elif a["key"] == b["key"]:
                    reason, score = "题名相同，请核对作者和出版信息", 0.99
                else:
                    x, y = a["key"][:400], b["key"][:400]
                    if min(len(x), len(y)) < 20 or min(len(x), len(y)) < .86 * max(len(x), len(y)):
                        continue
                    ratio = SequenceMatcher(None, x, y, autojunk=False)
                    if ratio.quick_ratio() < .92 or ratio.ratio() < .92:
                        continue
                    reason, score = "题名相似，请核对原文", min(.98, round(ratio.ratio(), 3))
                if a["preprint"] and not b["preprint"]:
                    preferred, other = right, left
                else:
                    preferred, other = left, right
                result.append(dict(id=preferred, ids=[other], reason=reason, score=score))
    return sorted(result, key=lambda r: (-r["score"], r["id"], r["ids"]))


def _references(data, pid):
    """Only inspect the selected paper's indexed reference sections, if present."""
    path = _safe(data / "fulltext.sqlite3")
    if not path.is_file():
        return set()
    refs = set()
    try:
        with contextlib.closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=.4)) as db:
            for (n,) in db.execute("SELECT n FROM docs WHERE paper=? AND si=0 AND error=''", (pid,)):
                for (text,) in db.execute(
                        "SELECT body FROM pages WHERE rowid BETWEEN ? AND ? AND rowid%2=1 LIMIT 200",
                        (n * 1000000, (n+1) * 1000000 - 1)):
                    refs.update(t.lower().rstrip(".,;") for t in _DOI.findall(text))
    except sqlite3.Error:
        pass  # A library can work without a full text index.
    return refs


def _related(data, rows, state, pid):
    _check(pid in rows, "未找到文献。")
    p = rows[pid]
    records = state["records"]
    parents = {child: main for main, ids in state["versions"].items() for child in ids}
    tags = set(records.get(pid, {}).get("tags", p["tags"]))
    refs = p["refs"] | _references(data, pid)
    results = {}
    for other, row in rows.items():
        primary = parents.get(other, other)
        if primary == parents.get(pid, pid) or row["missing"]:
            continue
        reasons, score = [], 0
        if row["doi"] in refs:
            score += 7
            reasons.append("本文引用")
        if p["doi"] in row["refs"]:
            score += 7
            reasons.append("引用本文")
        shared = refs & row["refs"]
        if shared:
            score += min(6, 2*len(shared))
            reasons.append("共同参考文献 " + str(len(shared)) + " 篇")
        materials = p["materials"] & row["materials"]
        if materials:
            reasons.append("材料 " + "、".join(sorted(materials)[:2]))
            score += min(8, 5*len(materials))
        authors = p["authors"].keys() & row["authors"].keys()
        if authors:
            reasons.append("作者 " + "、".join(p["authors"][k] for k in sorted(authors)[:2]))
            score += min(5, 2*len(authors))
        common = tags.intersection(records.get(other, {}).get("tags", row["tags"]))
        if common:
            reasons.append("主题 " + "、".join(sorted(common)[:2]))
            score += min(6, 2*len(common))
        words = p["words"] & row["words"]
        if words:
            score += 6 * len(words) / math.sqrt(len(p["words"]) * len(row["words"]))
            if not reasons and len(words) >= 2:
                reasons.append("题名 " + "、".join(sorted(words)[:2]))
        if reasons and (primary not in results or results[primary]["score"] < score):
            results[primary] = dict(id=primary, score=round(score, 3), reasons=reasons)
    return sorted(results.values(), key=lambda r: (-r["score"], r["id"]))


def _snapshot(data, state, force=False):
    """Retain eight local JSON restore points, at most one per five minutes for typing."""
    folder = _safe(data / "research-backups")
    folder.mkdir(exist_ok=True)
    files = sorted(folder.glob("state-[0-9]*.json"))
    if files and not force and time.time() - _safe(files[-1]).stat().st_mtime < 300:
        return
    path = folder / ("state-%019d.json" % time.time_ns())
    with tempfile.NamedTemporaryFile("w", dir=folder, encoding="utf-8", delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(_json(state))
            f.flush()
            os.fsync(f.fileno())
        finally:
            f.close()
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    for old in files[:-7]:
        _safe(old).unlink(missing_ok=True)


class ResearchStore:
    """One writable SQLite store per library. Compatible with one-shot DSH workers."""

    def __init__(self, data_dir, readonly=False):
        self.data = _safe(Path(data_dir).absolute())
        self.readonly = readonly
        self.catalog = self.data / "catalog.json"
        self.path = self.data / "research.sqlite3"
        self._lock = threading.RLock()
        self._cache = None
        self._candidates = None

    def _rows(self, stamp):
        if not self._cache or self._cache[0] != stamp:
            catalogue = _load(self.catalog, [])
            cache = _load(self.data / "citation_metadata.json", {})
            rows = catalogue["papers"] if isinstance(catalogue, dict) else catalogue
            _check(isinstance(rows, list), "无效的文献目录。")
            self._cache = (stamp, {
                _identifier(p["id"]): _metadata(p, cache.get(p["id"])) for p in rows
            })
            self._candidates = None
        return self._cache[1]

    def _initial(self):
        state = dict(records={}, projects=[], saved=[], glossary="", aliases={}, versions={}, revision=0)
        prefs = _load(self.data / "dsh-preferences.json", {})
        legacy = prefs.get("reading", {}) if isinstance(prefs, dict) else {}
        if isinstance(legacy, dict):
            for pid, entry in legacy.items():
                try:
                    _identifier(pid)
                    _record(entry)
                except ValueError:
                    continue
                state["records"][pid] = entry
        return state

    def _transaction(self, db, op, req):
        if self.readonly:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
        else:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS store (k TEXT PRIMARY KEY, value TEXT NOT NULL)")
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='store'").fetchone()

        def get(key, default=None):
            if not exists:
                return default
            row = db.execute("SELECT value FROM store WHERE k=?", (key,)).fetchone()
            return json.loads(row[0]) if row else default

        def put(key, value):
            if not self.readonly:
                db.execute("INSERT OR REPLACE INTO store VALUES (?, ?)", (key, _json(value)))

        state = get("state")
        new = state is None
        if new:
            state = self._initial()
        previous_rev = state["revision"]
        clocks = get("changed", {})
        supplied = req.get("revision")
        if supplied is not None:
            _check(type(supplied) is int and 0 <= supplied <= previous_rev, "无效的库版本。")

        def changed(path):
            key = _json(path)
            _check(supplied is None or clocks.get(key, -1) <= supplied, "版本冲突，请刷新后重试。")
            clocks[key] = previous_rev + 1

        stamp = []
        for path in [self.catalog, self.data / "citation_metadata.json"]:
            if _safe(path).is_file():
                info = path.stat()
                stamp.extend([info.st_size, info.st_mtime_ns])
            else:
                stamp.extend([0, 0])
        remapped = False
        if stamp != get("stamp"):
            rows = self._rows(stamp)
            aliases, timeline = _replacements(rows, get("identities", {}), state["aliases"])
            if aliases != state["aliases"]:
                _remap(state, aliases)
                remapped = True
            put("identities", timeline)
            put("stamp", stamp)
        if op == "write":
            _mutate(state, req, changed)
        elif op in ("merge", "unmerge"):
            changed(("versions",))
            _groups(state, self._rows(stamp), op, req)
            self._candidates = None
        if not self.readonly and (op in ("write", "merge", "unmerge") or remapped):
            state["revision"] += 1
            put("changed", clocks)
            put("state", state)
            _snapshot(self.data, state, force=op in ("unmerge", "merge") or remapped)
        elif new:
            put("state", state)
        db.commit()
        if op in ("duplicates", "related"):
            rows = self._rows(stamp)
            if op == "duplicates":
                version_key = _json(state["versions"])
                if not self._candidates or self._candidates[0] != version_key:
                    self._candidates = (version_key, _duplicates(rows, state["versions"]))
                items = self._candidates[1]
            else:
                key = _identifier(req.get("id"))
                items = _related(self.data, rows, state, state["aliases"].get(key, key))
            start = req.get("offset", 0)
            limit = req.get("limit", 8 if op == "related" else 50)
            _check(type(start) is int and start >= 0 and type(limit) is int and 1 <= limit <= 500)
            return dict(count=len(items), items=items[start:start+limit])
        if op == "resolve":
            key = _identifier(req.get("id"))
            pid = state["aliases"].get(key, key)
            primary = next((k for k, ids in state["versions"].items() if pid in ids), pid)
            return dict(id=pid, primary=primary, ids=[primary, *state["versions"].get(primary, [])],
                        record=state["records"].get(pid, {}))
        return dict(revision=state["revision"]) if req.get("brief") is True else state

    def handle(self, op, req=None):
        if self.readonly:
            _check(op in ("state", "related", "duplicates", "resolve"), "只读模式不支持此操作。")
        if req is None:
            req = {}
        _check(op in ("state", "write", "merge", "unmerge", "related", "duplicates", "resolve")
               and isinstance(req, dict))
        with self._lock:
            try:
                _safe(self.data)
                _check(self.data.is_dir(), "文献库数据目录不存在。")
                for suffix in ("", "-journal", "-wal", "-shm"):
                    _safe(self.data / (self.path.name + suffix))
                source = self.path
                if self.readonly:
                    source = self.path.as_uri() + "?mode=ro" if self.path.is_file() else ":memory:"
                with contextlib.closing(sqlite3.connect(source, timeout=10, uri=self.readonly)) as db:
                    return self._transaction(db, op, req)
            except sqlite3.Error as exc:
                raise ValueError("文献库正忙或不可写，请稍后重试。") from exc
