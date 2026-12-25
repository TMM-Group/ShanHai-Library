"""Single request over stdin/stdout. No web server or arbitrary shell command."""

import contextlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
import unicodedata

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
from src import library as lib, grouping, intake

CONFIG = Path(sys.argv[1]) if __name__ == "__main__" else None
STATE = "dsh-preferences.json"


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


def library_page(papers, identity, root, messages):
    groups = grouping.categories(root)
    # Always compose from shipped templates, never execute the user's index.html.
    payload = dict(
        library=identity["id"],
        papers=papers,
        categories=groups,
        revision=grouping.revision(papers, groups),
        prefs=lib.read_json(root / ".shanhai" / STATE, {}),
    )
    for paper in papers:
        paper["docs"] = [
            {k: d[k] for k in ("id", "path", "role", "missing") if k in d} for d in paper["docs"]
        ]
    page = (APP / "templates/library.html").read_text("utf8")
    css = (APP / "src/library.css").read_text("utf8") + """
    .detail-section{display:block}
    :root{font-size:15px;--nav:194px;--info:36%}
    @media(max-width:1120px){.brand span{display:none} .search select{max-width:125px}}
    @media(max-width:650px){.brand h1{font-size:16px}.end{gap:4px}header{gap:5px;padding:0 6px}}
    """
    code = (APP / "dsh/frame.js").read_text("utf8") + "\n" + (APP / "src/library.js").read_text("utf8")
    code = code.replace("/* SEARCH_SCRIPT */", (APP / "src/search.js").read_text("utf8"))
    page = page.replace("/* APP_STYLE */", css).replace("/* APP_SCRIPT */", code)
    encoded = (
        json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        .replace("<", "\\u003c")
        .replace("&", "\\u0026")
    )
    page = page.replace("__LIBRARY_JSON__", encoded)
    return dict(
        html=page,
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


def agent_read(root, rows, data):
    # The host checks a short-lived grant before forwarding agent requests.
    def fold(x):
        return unicodedata.normalize("NFKC", str(x)).casefold()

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
    terms = fold(data.get("query", "")).split()
    full = {}
    if terms and (root / ".shanhai/fulltext.sqlite3").is_file():
        from src.search_service import Service
        service = Service(root)
        try:
            result = service.handle("find", {"q": data["query"], "si": True})
            full = result["matches"]
        except ValueError:
            pass  # The metadata search still works if the PDF index is unavailable.
    records = lib.read_json(root / ".shanhai" / STATE, {}).get("reading", {})
    matches = []
    for row in rows:
        info = {k: row[k] for k in ("id", "category", *lib.TEXT_FIELDS, *lib.LIST_FIELDS) if k in row}
        for field in ("tags", "software"):
            if field in records.get(row["id"], {}):
                info[field] = records[row["id"]][field]
        info["docs"] = (
            [
                dict(
                    id=d["id"],
                    role=d["role"],
                    path=str(lib.physical(root, d)) if not d.get("missing") else None,
                )
                for d in row["docs"]
            ]
            if data.get("query") == row["id"]
            else [
                dict(id=d["id"], role=d["role"], path=d["path"], missing=bool(d.get("missing")))
                for d in row["docs"]
            ]
        )
        text = fold(json.dumps(info, ensure_ascii=False))
        if row["id"] in full or all(t in text for t in terms):
            matches.append(info)
    offset = max(0, int(data.get("offset", 0)))
    batch = matches[offset : offset + 8]
    if full:
        hits = service.handle("evidence", {"key": result["key"], "ids": [p["id"] for p in batch]})
        for paper in batch:
            paper["hits"] = [
                {k: v for k, v in hit.items() if k != "text"}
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
    root = Path(cfg["library"])
    require(resolve_root(root) == root, "文献目录已改变，请重新选择。")
    guard(root)
    state = root / ".shanhai"
    c = {**lib.DEFAULT, **cfg}
    # A standalone copy can use a custom port, retained when regenerating its offline page.
    if (root / "index.html").exists():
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
    identity = lib.read_json(state / "identity.json", {})
    require(identity.get("id") and request.get("key") == identity["id"], "文献库已切换，请刷新后重试。")
    if op == "lookup":
        from src.search_service import Service

        data = request["data"]
        operation, params = data["op"], data["request"]
        require(operation in ("find", "evidence", "status"), "仅支持本地搜索。")
        service = Service(root)
        if operation == "status":
            from src import local_search
            return dict(local_search.status(), available=False, running=False, failed=False)
        # One worker per request. Reconstruct results from local criteria only.
        if operation == "evidence":
            params["key"] = service.handle("find", params["criteria"])["key"]
        return service.handle(operation, params)
    if op in ("search", "inbox"):
        return agent_read(root, lib.read_json(state / "catalog.json", []), request)
    with lib.locked(root):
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
                    "right-grip",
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
                prefs.setdefault("reading", {})[change["id"]] = change["entry"]
            else:
                prefs[key] = request["value"]
            lib.write_json(state / STATE, prefs)
            return True
        rows = lib.read_json(state / "catalog.json", [])
        if op == "group":

            def publish(updated, groups):
                lib.write_json(state / "catalog.json", updated)
                lib.write_page(root, updated, groups, identity, c["port"])

            return grouping.apply(root, rows, request["data"], publish)
        if op in ("open", "reveal"):
            doc = next(
                (d for row in rows for d in row["docs"] if d["id"] == request["data"]["id"]), None
            )
            require(doc, "未找到这份 PDF，请刷新。")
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


if __name__ == "__main__":
    try:
        print(json.dumps(dict(ok=True, value=dispatch(json.load(sys.stdin))), ensure_ascii=False))
    except Exception as error:
        print(json.dumps(dict(ok=False, error=str(error)), ensure_ascii=False))
