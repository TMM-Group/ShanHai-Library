"""Plan nested moves through the same journal as first-level categories."""
from pathlib import Path
import hashlib
import os
import stat


def redirected(path):
    return path.is_symlink() or bool(path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT) if os.name=="nt" else path.is_symlink()


def directory(root, groups, name, check):
    if not isinstance(name,str) or name.split("/")[0] not in groups or "\\" in name:
        raise ValueError("Invalid category")
    path=root
    for part in name.split("/"):
        check(part)
        path=path / part
        if not path.is_dir() or redirected(path) or path.resolve()!=path:
            raise ValueError("目录不存在或已重定向")
    return path


def children(root, groups, name, check):
    parent=directory(root,groups,name,check)
    result=[]
    for d in parent.iterdir():
        try:
            check(d.name)
        except ValueError:
            continue
        if d.is_dir() and not redirected(d):
            result.append(d.relative_to(root).as_posix())
    return sorted(result,key=str.casefold)


def plan(root,stage,rows,groups,req,check,operation,verify,legacy=False):
    mode=req["action"]
    attr="pdf_path" if legacy else "path"
    docs="documents" if legacy else "docs"
    if mode=="move":
        target=directory(root,groups,req["target"],check)
        ids=req["ids"]
        by_id={p["id"]:p for p in rows}
        if not isinstance(ids,list) or not ids or len(set(ids))!=len(ids) or any(i not in by_id for i in ids):
            raise ValueError("选择已变化")
        seen=set()
        moves,changed=[],[]
        for ident in ids:
            row=by_id[ident]
            moved=False
            for d in row[docs]:
                src=verify(d)
                directory(root,groups,src.parent.relative_to(root).as_posix(),check)
                dest=target/src.name
                if src==dest:
                    continue
                if src.name.casefold() in seen or os.path.lexists(dest):
                    raise ValueError("目标存在同名文件 / File conflict: "+src.name)
                seen.add(src.name.casefold())
                h=hashlib.sha256()
                with src.open("rb") as stream:
                    for part in iter(lambda:stream.read(1048576),b""):
                        h.update(part)
                if h.hexdigest()[:20]!=d["id"] or h.hexdigest()!=d.get("sha256",h.hexdigest()):
                    raise ValueError("PDF 内容已改变，请先更新索引。")
                moves.append(operation(src,dest))
                d[attr]=dest.relative_to(root).as_posix()
                moved=True
                if legacy and d["id"]==ident:
                    row[attr]=d[attr]
            if moved:
                row["category"]=req["target"].split("/")[0]
                changed.append(row)
        return moves,changed
    if mode not in ("create","rename"):
        raise ValueError("Invalid folder operation")
    parent,sep,name=req["target"].rpartition("/")
    if not sep:
        raise ValueError("No parent folder")
    check(name)
    folder=directory(root,groups,parent,check)
    dest=folder/name
    if any(p.name.casefold()==name.casefold() for p in folder.iterdir()):
        raise ValueError("已有同名文件或目录。")
    if mode=="create":
        src=stage/"new-folder"
        src.mkdir()
        return [operation(src,dest)],[]
    src=directory(root,groups,req["source"],check)
    if src.parent!=folder:
        raise ValueError("请在同一目录下重命名。")
    changed=[]
    for row in rows:
        affected=False
        for d in row[docs]:
            path=root/d[attr]
            if path.is_relative_to(src):
                verify(d)
                d[attr]=(dest/path.relative_to(src)).relative_to(root).as_posix()
                if legacy and d["id"]==row["id"]:
                    row[attr]=d[attr]
                affected=True
        if affected:
            changed.append(row)
    return [operation(src,dest)],changed
