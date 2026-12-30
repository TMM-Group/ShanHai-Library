"""Keep the public catalogue and its physical category folders in one transaction."""
import ctypes
import errno
import hashlib
import json
import ntpath
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import sys


class Conflict(ValueError):
    pass


def reserved(name):
    if hasattr(ntpath, "isreserved"):
        return ntpath.isreserved(name)
    return PureWindowsPath(name).is_reserved()


def check_name(name):
    if (not isinstance(name, str) or not name or name != name.strip()
            or name.startswith((".", "_")) or name.endswith(".") or name.casefold() == "inbox"
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or reserved(name)
            or len(name.encode("utf-16-le")) > 510):
        raise ValueError("分类名称无效 / Invalid category name.")


def redirected(path):
    if not os.path.lexists(path):
        return False
    return path.is_symlink() or bool(getattr(path.lstat(), "st_file_attributes", 0)
                                     & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def categories(root):
    program = Path(__file__).resolve().parents[1]
    result = []
    for path in root.iterdir():
        if path == program or (program == root and path.name in {"assets","docs","src","templates","tests"}):
            continue
        try:
            check_name(path.name)
        except ValueError:
            continue
        if path.is_dir() and not redirected(path):
            result.append(path.name)
    return sorted(result, key=lambda name: (name.casefold(), name))


def revision(papers, groups):
    value = json.dumps([groups, papers], sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(value.encode("utf8")).hexdigest()


def no_replace(source, destination):
    """Use an exclusive rename on each supported OS, even if a file appears after preflight."""
    if os.name == "nt":
        source.rename(destination)
        return
    libc = ctypes.CDLL(None, use_errno=True)
    args = (os.fsencode(source), os.fsencode(destination))
    if sys.platform.startswith("linux") and hasattr(libc, "renameat2"):
        rc = libc.renameat2(-100, args[0], -100, args[1], 1)  # RENAME_NOREPLACE
    elif sys.platform == "darwin" and hasattr(libc, "renamex_np"):
        rc = libc.renamex_np(*args, 4)  # RENAME_EXCL
    else:
        raise OSError(errno.ENOTSUP, "This system cannot guarantee an exclusive rename.")
    if rc:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), str(destination))


def file_id(path):
    info = path.lstat()
    return [info.st_dev, info.st_ino]


def same(path, expected):
    return os.path.lexists(path) and file_id(path) == expected


def operation(root, source, dest):
    return [source.relative_to(root).as_posix(), dest.relative_to(root).as_posix(), file_id(source)]


def indexed_pdf(root, groups, doc):
    rel = Path(doc["path"])
    if (rel.is_absolute() or rel.drive or ".." in rel.parts or len(rel.parts) < 2
            or rel.parts[0] not in groups or rel.suffix.casefold() != ".pdf"):
        raise ValueError("Invalid catalogue path: " + str(rel))
    path = root / rel
    if doc.get("missing") or not path.is_file() or path.resolve() != path or redirected(path):
        raise Conflict("PDF 缺失或路径已变化 / PDF missing or moved: " + str(rel))
    return path


def move_plan(root, papers, groups, ids, target):
    lookup = {p["id"]: p for p in papers}
    if (not isinstance(ids, list) or not ids or len(ids) > len(lookup)
            or any(not isinstance(i, str) or i not in lookup for i in ids) or len(set(ids)) != len(ids)):
        raise ValueError("所选文献已变化 / Invalid selection.")
    if target.name not in groups:
        raise Conflict("目标分类已变化 / Target category changed.")
    moves, seen, changed = [], set(), []
    for ident in ids:
        paper = lookup[ident]
        moved = False
        for doc in paper["docs"]:
            src = indexed_pdf(root, groups, doc)
            dest = target / src.name
            key = dest.name.casefold()
            if key in seen or (src != dest and os.path.lexists(dest)):
                raise Conflict("目标有同名文件 / Filename conflict: " + dest.name)
            seen.add(key)
            h = hashlib.sha256()
            with src.open("rb") as stream:
                for block in iter(lambda: stream.read(1024*1024), b""):
                    h.update(block)
            if h.hexdigest() != doc["sha256"]:
                raise Conflict("PDF 内容已变化 / PDF changed: " + src.name)
            if src != dest:
                moves.append(operation(root, src, dest))
                doc["path"] = dest.relative_to(root).as_posix()
                moved = True
        if moved:
            paper["category"] = target.name
            changed.append(paper)
    return moves, changed


def plan(root, stage, papers, groups, request):
    action, name = request.get("action"), request.get("target")
    if isinstance(name,str) and "/" in name:
        from .subfolders import plan as nested
        return nested(root,stage,papers,groups,request,check_name,
                      lambda a,b:operation(root,a,b),lambda d:indexed_pdf(root,groups,d))
    check_name(name)
    target = root / name
    if action == "move":
        return move_plan(root, papers, groups, request.get("ids"), target)
    if action not in {"create", "rename"}:
        raise ValueError("Unknown category action.")
    old = request.get("source") if action == "rename" else None
    if action == "rename" and (not isinstance(old, str) or old not in groups):
        raise Conflict("原分类已变化 / Source category changed.")
    if name == old:
        return [], []
    case_only = old is not None and name.casefold() == old.casefold()
    matches = [entry for entry in root.iterdir() if entry.name.casefold() == name.casefold()]
    if any(not case_only or p.name != old for p in matches):
        raise Conflict("同名分类或文件已存在 / Name already exists: " + name)
    if action == "create":
        source = stage / "new-folder"
        source.mkdir()
        return [operation(root, source, target)], []
    source = root / old
    from . import pdf_recycle
    recycled = pdf_recycle.stored(root/".shanhai")
    changed = []
    for paper in papers:
        affected = False
        for doc in paper["docs"]:
            rel = Path(doc["path"])
            if rel.parts[0] == old:
                if doc["id"] not in recycled:
                    indexed_pdf(root, groups, doc)
                doc["path"] = (Path(name) / Path(*rel.parts[1:])).as_posix()
                if doc["role"] == "main":
                    paper["category"] = name
                affected = True
        if affected:
            changed.append(paper)
    return [operation(root, source, target)], changed


def finish(stage):
    finished = stage.with_name("finished-change")
    stage.rename(finished)
    shutil.rmtree(finished, ignore_errors=True)


def recover(root):
    state = root / ".shanhai"
    finished, stage = state / "finished-change", state / "pending-change"
    if finished.exists():
        shutil.rmtree(finished)
    if not stage.exists():
        return
    journal = stage / "moves.json"
    if journal.exists():
        for old, new, expected in reversed(json.loads(journal.read_text("utf8"))):
            src, dest = root / old, root / new
            if any(".." in p.parts or not p.is_relative_to(root) or p.parent.resolve() != p.parent
                   for p in (src, dest)):
                raise Conflict("Invalid recovery path.")
            if same(src, expected):
                if old != new and os.path.lexists(dest) and src.samefile(dest) and old.casefold() == new.casefold():
                    dest.rename(src)
                continue
            if not same(dest, expected) or os.path.lexists(src):
                raise Conflict("请检查恢复路径 / Check recovery path: " + old)
            if src == stage / "new-folder" and any(dest.iterdir()):
                raise Conflict("新分类已有文件 / New folder is no longer empty: " + new)
            no_replace(dest, src)
        for name, dest in (("catalog", state/"catalog.json"), ("index", root/"index.html")):
            temp = stage / "restore.tmp"
            shutil.copyfile(stage / name, temp)
            temp.replace(dest)
    finish(stage)


def apply(root, papers, request, publish):
    """Caller holds the library writer lock. Restore the last complete version on failure."""
    groups = categories(root)
    if request.get("revision") != revision(papers, groups):
        raise Conflict("索引已变化，请更新并刷新 / Update the index and refresh this page.")
    stage = root / ".shanhai/pending-change"
    stage.mkdir()
    try:
        moves, changed = plan(root, stage, papers, groups, request)
        if moves:
            shutil.copyfile(root / ".shanhai/catalog.json", stage / "catalog")
            shutil.copyfile(root / "index.html", stage / "index")
            temp = stage / "moves.tmp"
            temp.write_text(json.dumps(moves), encoding="utf8")
            temp.rename(stage / "moves.json")
            for old, new, expected in moves:
                src, dest = root / old, root / new
                if not same(src, expected) or src.parent.resolve() != src.parent or dest.parent.resolve() != dest.parent:
                    raise Conflict("路径已变化 / Path changed: " + old)
                no_replace(src, dest)
            groups = categories(root)
            publish(papers, groups)
        result = {"rows": changed, "categories": groups, "revision": revision(papers, groups)}
        finish(stage)
        return result
    except BaseException:
        recover(root)
        raise
