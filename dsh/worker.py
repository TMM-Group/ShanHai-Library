"""Local stdio bridge. A panel can reuse a worker for a single selected library."""

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import subprocess
import sys
import tempfile

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
from src import library as lib, grouping, intake

CONFIG = Path(sys.argv[1]) if __name__ == "__main__" else None
STATE = "dsh-preferences.json"
_service = None


def library_paths(selected, expected=False):
    """Recognize the existing custom catalogue, without importing its application."""
    require(resolve_root(selected) == selected, "文献目录已改变，请重新选择。")
    direct = selected.name.casefold() == "shanhai-library" and (
        (selected / "data").exists() or expected
    )
    root = selected.parent if direct else selected
    data = (selected if direct else selected / "shanhai-library") / "data"
    if not expected and not direct and ((root / ".shanhai/catalog.json").is_file() or not data.exists()):
        guard(root)
        return root, None
    require(root.parent != root and root != Path.home().resolve(), "请使用独立的文献目录。")
    for p in (root, data.parent, data):
        require(p.is_dir() and not grouping.redirected(p), "定制库目录已改变，请重新选择。")
    for p in data.glob("*"):
        require(not grouping.redirected(p), "定制库含重定向路径，已停止操作：" + p.name)
    require((data / "catalog.json").is_file(), "未找到定制库题录，已停止操作。")
    return root, data


def custom_rows(data):
    from src.workspace import catalog

    rows = list(catalog(data).values())
    for row in rows:
        require(isinstance(row.get("documents"), list), "定制库题录格式不兼容。")
        for doc, original in zip(row["docs"], row["documents"]):
            rel = Path(doc["path"])
            require(not rel.anchor and ".." not in rel.parts and ":" not in doc["path"]
                    and rel.suffix.casefold() == ".pdf", "定制库 PDF 路径无效。")
            doc.update(stamp=original.get("file_stamp"), sha256=original.get("sha256"))
    return rows


class CustomPanel:
    def __init__(self, root, data):
        from src import search_paths
        search_paths.use(root, data)
        from src import local_search
        self.root, self.custom = root, data
        self.search = local_search.Search()

    def handle(self, op, params):
        from src import workspace
        if op == "find":
            return self.search.find(params)
        if op == "evidence":
            return self.search.evidence(params)
        if op == "children":
            prefix = params["path"] + "/"
            paths = (doc["path"] for row in workspace.catalog(self.custom).values() for doc in row["docs"])
            items = {prefix + p[len(prefix):].split("/")[0] for p in paths
                     if p.startswith(prefix) and "/" in p[len(prefix):]}
            return {"items": sorted(items, key=str.casefold)}
        return workspace.service(self.custom, op, params)


def service_for(root, custom=None):
    # Search paths are scoped to one interpreter. The host restarts on library changes.
    global _service
    if _service is None:
        from src.search_service import Service
        _service = CustomPanel(root, custom) if custom else Service(root)
    require(_service.root == root and getattr(_service, "custom", None) == custom, "文献库已切换，请刷新后重试。")
    return _service


def open_pdf(root, doc, cfg, page):
    path = lib.physical(root, doc)
    if page is not None:
        require(type(page) is int and 1 <= page < 500000, "页码无效。")
        reader = Path(cfg.get("reader") or "").expanduser()
        if reader.is_file():
            name = reader.name.casefold()
            if name in {"foxitpdfreader.exe", "foxitreader.exe", "foxitpdfeditor.exe",
                        "acrord32.exe", "acrobat.exe"}:
                subprocess.Popen([str(reader), "/A", f"page={page}", str(path)])
                return True
            if name == "sumatrapdf.exe":
                subprocess.Popen([str(reader), "-page", str(page), str(path)])
                return True
            if name in {"evince", "okular"}:
                subprocess.Popen([str(reader), "-p", str(page), str(path)])
                return True
    lib.desktop("open", path, cfg)
    return True


def require(condition, message):
    if not condition:
        raise ValueError(message)


def resolve_root(path):
    try:
        return path.resolve(strict=True)
    except PermissionError:
        # Some Windows volumes deny GetFinalPathNameByHandle even to readable folders.
        # Accept only existing, ordinary directories with no redirected component.
        if os.name != "nt" or ".." in path.parts or not path.is_absolute():
            raise
        import stat
        for part in (path, *path.parents):
            info = part.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise
        return path.resolve()


def guard(root):
    require(root.is_absolute() and root.is_dir(), "请选择一个已存在的本地文献目录。")
    require(
        root.parent != root and root != Path.home().resolve() and not APP.is_relative_to(root),
        "请选择专门存放文献的子目录，请勿使用磁盘根目录、用户主目录或程序目录。",
    )
    state = root / ".shanhai"
    for p in [state, root / "Inbox", root / "index.html", root / "_导出", *state.glob("*")]:
        require(not grouping.redirected(p), "检测到重定向路径，已停止操作：" + p.name)
    if (root / "index.html").exists():
        require(
            (state / "identity.json").is_file() and (state / "catalog.json").is_file(),
            "这里已有其他 index.html。为避免覆盖，请选择空目录或已有的山海文献库。",
        )
        with (root / "index.html").open("rb") as f:
            require(b"ShanHai Library" in f.read(2048), "已有的 index.html 不属于山海文献库，未覆盖。")
    if (root / "_文献整理").exists() and not (state / "catalog.json").exists():
        raise ValueError("检测到旧版「_文献整理」库。请先复制到单独目录迁移，避免覆盖旧索引。")


def reader_dialog():
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        # Native file picker works even when the DSH Python build omits Tk.
        class OPENFILENAMEW(ctypes.Structure):
            _fields_ = [
                ("size", wintypes.DWORD),
                ("owner", wintypes.HWND),
                ("instance", wintypes.HINSTANCE),
                ("filters", wintypes.LPCWSTR),
                ("custom", wintypes.LPWSTR),
                ("customSize", wintypes.DWORD),
                ("filterIndex", wintypes.DWORD),
                ("file", wintypes.LPWSTR),
                ("maxFile", wintypes.DWORD),
                ("titleBuffer", wintypes.LPWSTR),
                ("titleSize", wintypes.DWORD),
                ("directory", wintypes.LPCWSTR),
                ("title", wintypes.LPCWSTR),
                ("flags", wintypes.DWORD),
                ("offset", wintypes.WORD),
                ("extOffset", wintypes.WORD),
                ("ext", wintypes.LPCWSTR),
                ("data", wintypes.LPARAM),
                ("hook", ctypes.c_void_p),
                ("template", wintypes.LPCWSTR),
                ("reserved", ctypes.c_void_p),
                ("reserved2", wintypes.DWORD),
                ("flagsEx", wintypes.DWORD),
            ]

        buf = ctypes.create_unicode_buffer(32768)
        dialog = OPENFILENAMEW()
        dialog.size = ctypes.sizeof(dialog)
        dialog.file = ctypes.cast(buf, wintypes.LPWSTR)
        dialog.maxFile = len(buf)
        dialog.filters = "PDF 阅读器 (*.exe)\0*.exe\0\0"
        dialog.title = "选择本机 PDF 阅读器"
        dialog.flags = 0x00080000 | 0x00001000 | 0x00000800 | 0x00000008
        if not ctypes.windll.comdlg32.GetOpenFileNameW(ctypes.byref(dialog)):
            return ""
        path = Path(buf.value)
        require(path.is_file() and path.suffix.lower() == ".exe", "请选择本机安装的 PDF 阅读器。")
        return str(path)
    from tkinter import Tk, filedialog

    window = Tk()
    window.withdraw()
    try:
        window.attributes("-topmost", True)
        path = filedialog.askopenfilename(
            parent=window,
            title="选择本机 PDF 阅读器的程序文件",
            filetypes=[("PDF reader", "*.exe" if os.name == "nt" else "*")],
        )
        if path:
            require(
                Path(path).is_file()
                and (
                    Path(path).suffix.lower() == ".exe" if os.name == "nt" else os.access(path, os.X_OK)
                ),
                "请选择可执行的 PDF 阅读器。",
            )
        return path
    finally:
        window.destroy()


def library_page(papers, identity, root, messages, custom=None):
    groups = (sorted({p["category"] for p in papers if p.get("category")})
              if custom else grouping.categories(root))
    # Always compose from shipped templates, never execute the user's index.html.
    from src.workspace import compact, render
    payload = dict(
        library=identity["id"],
        papers=[compact(row) for row in papers],
        categories=groups,
        revision=identity["id"] if custom else grouping.revision(papers, groups),
        filesReadOnly=bool(custom),
        prefs=lib.read_json((custom or root / ".shanhai") / STATE, {}),
    )
    # Reading records now live in the per-library store. Do not embed stale notes.
    payload["prefs"].pop("reading", None)
    page = render(payload, frame=True)
    return dict(
        html=page,
        filesReadOnly=bool(custom),
        count=len(papers),
        issues=messages[:100],
        issueCount=len(messages),
        key=identity["id"],
    )


def export_file(root, rows, data):
    folder = root / "_导出"
    folder.mkdir(exist_ok=True)
    require(folder.resolve().parent == root and not grouping.redirected(folder), "导出目录不可用")
    name = data["name"]
    require(
        re.fullmatch(r"ShanHai-(?:reading\.json|[0-9]+\.(?:ris|enw|bib|md|csv|zip))", name),
        "导出文件名无效",
    )
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as temp:
        path = Path(temp.name)
    try:
        if name.endswith(".zip"):
            lib.zip_selection(root, rows, data["ids"], data["si"], path)
        else:
            path.write_text(data["text"], encoding="utf8", newline="")
        dest = folder / name
        if dest.exists():
            dest = dest.with_stem(dest.stem + "-" + secrets.token_hex(4))
        grouping.no_replace(path, dest)
        return str(dest)
    finally:
        path.unlink(missing_ok=True)


def agent_read(root, rows, data, custom=None):
    # The host checks a short-lived grant before forwarding agent requests.
    if data["op"] == "inbox":
        files = intake.source_files(root)
        start = max(0, int(data.get("offset", 0)))
        return dict(
            categories=grouping.categories(root),
            count=len(files),
            files=[
                dict(source=p.relative_to(root).as_posix(), sha256=lib.digest(p), path=str(p))
                for p in files[start : start + 12]
            ],
        )
    from src.research_store import ResearchStore
    state = ResearchStore(custom or root / ".shanhai", readonly=True).handle("state", {})
    records = state["records"]
    query = data.get("query", "")
    require(isinstance(query, str) and len(query) <= 360, "检索词过长或无效。")
    query = query.strip()
    target = state["aliases"].get(query, query)
    exact = bool(re.fullmatch(r"[a-f0-9]{20}", target)) or (custom is not None and any(p["id"] == target for p in rows))
    service = service_for(root, custom)
    result = service.search.find({"q": query, "si": True}) if query and not exact else {}
    full = result.get("matches", {})
    qualified = set(result.get("metadata", ())) | full.keys()
    matches = []
    for row in rows:
        pid = row["id"]
        if pid in state["aliases"] or (exact and pid != target):
            continue
        if query and not exact and pid not in qualified:
            continue
        # Never feed notes, saved questions, projects, custom dictionaries or raw
        # evidence back to a model. Limit the grant to public citation fields and tags.
        reading = records.get(pid, {})
        labels = {k: reading.get(k, row.get(k, [])) for k in ("tags", "software")}
        matches.append((row, labels))
    matches.sort(key=lambda item: -full.get(item[0]["id"], 0))
    offset = max(0, int(data.get("offset", 0)))
    batch = []
    for row, labels in matches[offset : offset + 8]:
        info = {k: row[k] for k in ("id", "category", *lib.TEXT_FIELDS, "authors")
                if k in row and k != "evidence"}
        info.update(labels)
        info["docs"] = [
            dict(id=d["id"], role=d["role"], missing=bool(d.get("missing")),
                 path=((str(lib.physical(root, d)) if not d.get("missing") else None)
                       if exact else d["path"]))
            for d in row["docs"]
        ]
        batch.append(info)
    if full:
        hits = service.handle("evidence", {"key": result["key"], "ids": [p["id"] for p in batch]})
        for paper in batch:
            paper["hits"] = [
                {k: hit[k] for k in ("doc", "page", "si", "refs", "ocr") if k in hit}
                for hit in hits.get(paper["id"], [])
            ]
    return dict(count=len(matches), papers=batch)


def validate_plan(root, rows, data):
    plan = data["plan"]
    require(
        isinstance(plan, dict) and set(plan).issubset({"files", "papers"}),
        "需要包含 files 或 papers 的 JSON 对象",
    )
    require(plan.get("files") or plan.get("papers"), "计划中没有文件或题录。")
    actions = intake.prepare(
        root,
        grouping.categories(root),
        dict(files=plan.get("files", [])),
        rows,
        lib.digest,
        lib.FILENAME,
    )
    with tempfile.TemporaryDirectory() as directory:
        edits_path = Path(directory) / "review.json"
        lib.write_json(edits_path, dict(papers=plan.get("papers", [])))
        edits = lib.load_edits(edits_path)
    valid = {p["id"] for p in rows}
    valid.update(
        sha[:20]
        for status, src, dst, sha in actions
        if status == "MOVE" and not lib.SUPPLEMENT.search(dst.stem)
    )
    require(set(edits) <= valid, "题录 ID 必须为已有正文 ID 或即将归档的正文 SHA-256 前 20 位。")
    preview = [
        dict(
            status=s,
            source=a.relative_to(root).as_posix(),
            destination=b.relative_to(root).as_posix() if b else "",
        )
        for s, a, b, _ in actions
    ]
    from hashlib import sha256

    token = sha256(
        json.dumps(
            [preview, edits, plan, grouping.revision(rows, grouping.categories(root))], sort_keys=True
        ).encode()
    ).hexdigest()
    return actions, edits, dict(files=preview, papers=edits, token=token)


def dispatch(request):
    op = request["op"]
    require(sys.version_info >= (3, 10), "Python 3.10+")
    if op == "ping":
        return sys.version.split()[0]
    cfg = lib.read_json(CONFIG, {})
    if op == "status":
        return dict(path=cfg.get("library", ""), reader=cfg.get("reader", ""))
    if op == "pick-reader":
        path = reader_dialog()
        if path:
            cfg["reader"] = path
            lib.write_json(CONFIG, cfg)
        return cfg.get("reader", "")
    if op == "system-reader":
        cfg["reader"] = ""
        lib.write_json(CONFIG, cfg)
        return ""
    if op == "choose":
        require(Path(request["path"]).is_absolute(), "请输入绝对路径，或使用「选择目录」。")
        cfg["library"] = str(resolve_root(Path(request["path"])))
    require(cfg.get("library"), "请先连接文献目录。")
    root, custom = library_paths(Path(cfg["library"]), op != "choose" and cfg.get("custom"))
    state = custom or root / ".shanhai"
    if custom:
        identity = {"id": hashlib.sha256(os.path.normcase(str(custom)).encode()).hexdigest()[:24]}
        if op in ("choose", "load"):
            page = library_page(custom_rows(custom), identity, root, [], custom)
            cfg["custom"] = True
            lib.write_json(CONFIG, cfg)
            return page
        require(op in ("lookup", "prefs", "search", "open", "reveal", "export"),
                "定制库仅支持读取文献和管理工作台，请在原程序中更新索引、移动或修改题录。")
    else:
        cfg.pop("custom", None)
    c = {**lib.DEFAULT, **cfg}
    # A standalone copy can use a custom port, retained when regenerating its offline page.
    if not custom and op in ("choose", "load", "group", "apply") and (root / "index.html").exists():
        with (root / "index.html").open("rb") as index:
            index.seek(max(0, (root / "index.html").stat().st_size - 70000))
            port = re.search(rb'"port":(\d+),"categories":', index.read())
            if port:
                c["port"] = int(port[1])
    if op in ("choose", "load"):
        with contextlib.redirect_stdout(io.StringIO()) as log:
            rows, identity = lib.update(c)
        if op == "choose":
            lib.write_json(CONFIG, cfg)
        return library_page(rows, identity, root, log.getvalue().splitlines()[:-1])
    if not custom:
        identity = lib.read_json(state / "identity.json", {})
    require(identity.get("id") and request.get("key") == identity["id"], "文献库已切换，请刷新后重试。")
    if op == "lookup":
        from src import workspace
        data = request["data"]
        operation, params = data["op"], data["request"]
        require(isinstance(operation, str) and isinstance(params, dict), "请求无效。")
        require(operation in ("find", "evidence", "status", *workspace.EXTRA)
                and operation != "compare-ai", "侧栏只支持本地工作台操作。")
        service = service_for(root, custom)
        from src import local_search
        if operation == "status":
            return dict(local_search.status(), available=False, running=False, failed=False)
        if operation == "find" and not local_search.DB.is_file():
            return service.search.find({**params, "metadataOnly": True})
        if operation == "evidence":
            # Reuse the exact query for paging. Rebuild once after idle eviction.
            with service.search.lock:
                present = any(r[0]["key"] == params.get("key") for r in service.search.cache.values())
            if not present and isinstance(params.get("criteria"), dict):
                params = {**params, "key": service.search.find(params["criteria"])["key"]}
        result = service.handle(operation, params)
        if operation == "state" and "versions" in result:
            from src.page_index import coverage
            try:
                result["recognizedPages"] = coverage(state)[1]
            except (ValueError, OSError, sqlite3.Error):
                result["recognizedPages"] = None
        return result
    if op in ("search", "inbox"):
        from src.workspace import catalog
        rows = custom_rows(custom) if custom else catalog(state).values() if op == "search" else ()
        return agent_read(root, rows, request, custom)
    with (contextlib.nullcontext() if custom else lib.locked(root)):
        if op == "prefs":
            key = request["field"]
            require(
                key
                in (
                    "record",
                    "language",
                    "reading",
                    "nav-open",
                    "info-open",
                    "left-grip",
                    "right-grip", "theme", "density", "search", "folded",
                ),
                "设置项无效",
            )
            prefs = lib.read_json(state / STATE, {})
            if key == "record":
                change = request["value"]
                require(
                    re.fullmatch("[a-f0-9]{20}", change["id"]) and isinstance(change["entry"], dict),
                    "阅读记录无效",
                )
                service_for(root, custom).handle("write", {"records": {change["id"]: change["entry"]}, "brief": True})
                return True
            elif key == "reading":
                service_for(root, custom).handle("write", {"records": request["value"], "brief": True})
                return True
            else:
                prefs[key] = request["value"]
            lib.write_json(state / STATE, prefs)
            return True
        rows = custom_rows(custom) if custom else lib.read_json(state / "catalog.json", [])
        if op == "group":

            def publish(updated, groups):
                lib.write_json(state / "catalog.json", updated)
                lib.write_page(root, updated, groups, identity, c["port"])

            return grouping.apply(root, rows, request["data"], publish)
        if op in ("open", "reveal"):
            doc = next(
                (d for row in rows for d in row["docs"] if d["id"] == request["data"]["id"]), None
            )
            from src.pdf_recycle import stored
            require(doc and doc["id"] not in stored(state), "未找到这份 PDF，请刷新。")
            if op == "open":
                if custom and c.get("reader"):
                    require(not Path(c["reader"]).resolve().is_relative_to(root), "请选择库外的 PDF 阅读器。")
                return open_pdf(root, doc, c, request["data"].get("page"))
            lib.desktop(op, lib.physical(root, doc), c)
            return True
        if op == "export":
            return export_file(root, rows, request["data"])
        if op not in ("preview", "apply"):
            raise ValueError("不支持的操作。")
        # Use the same duplicate checks as file-inbox even if Explorer has changed since loading.
        rows, _ = lib.scan(
            root, grouping.categories(root), rows, lib.read_json(state / "reviews.json", {})
        )
        actions, edits, summary = validate_plan(root, rows, request)
        if op == "preview":
            return summary
        require(request.get("token") == summary["token"], "预览已过期，请重新核对。")
        moved = []
        try:
            for action in actions:
                if action[0] == "MOVE":
                    intake.execute([action], lib.digest)
                    moved.append(action)
        except Exception:
            for _, source, dest, _ in reversed(moved):
                grouping.no_replace(dest, source)
            raise
    with contextlib.redirect_stdout(io.StringIO()):
        lib.update(c, edits)
    return dict(moved=len(moved), reviewed=len(edits))


def reply(raw):
    try:
        value = dispatch(json.loads(raw))
        return dict(ok=True, value=value)
    except Exception as error:
        return dict(ok=False, error=str(error))


if __name__ == "__main__":
    stream = sys.argv[2:] == ["--session"]
    for raw in (sys.stdin.buffer if stream else [sys.stdin.buffer.read()]):
        packet = json.dumps(reply(raw), ensure_ascii=False, separators=(",", ":"))
        sys.stdout.buffer.write(packet.encode("utf8") + b"\n")
        sys.stdout.buffer.flush()
