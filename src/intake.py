"""Preview and apply a student-reviewed inbox filing plan."""
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re


def source_files(root):
    return sorted(p for p in [*root.glob("*"),*(root/"Inbox").rglob("*")]
                  if p.suffix.casefold()==".pdf" and p.is_file() and not p.is_symlink()
                  and p.resolve().is_relative_to(root))


def path_for(root, raw):
    if not isinstance(raw,str) or not raw or "\\" in raw:
        raise ValueError("Use a library-relative path with forward slashes.")
    posix,win=PurePosixPath(raw),PureWindowsPath(raw)
    if posix.is_absolute() or win.drive or any(x in ("",".","..") or
            re.search(r'[<>:"|?*\x00-\x1f]',x) or x.endswith((" ",".")) or
            re.fullmatch(r"(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?",x,re.I) for x in raw.split("/")):
        raise ValueError("Invalid relative path: "+raw)
    p=root.joinpath(*posix.parts)
    if not p.resolve().is_relative_to(root) or p.suffix.casefold()!=".pdf":
        raise ValueError("Invalid PDF path: "+raw)
    return p


def prepare(root, categories, rows, existing, digest, name_pattern):
    if not isinstance(rows,dict) or not isinstance(rows.get("files"),list):
        raise ValueError('Expected {"files": [...]}')
    seen,targets,actions=set(),{},[]
    known={d["sha256"]:root/d["path"] for p in existing for d in p["docs"]
           if not d.get("missing") and (root/d["path"]).is_file()}
    for row in rows["files"]:
        if not isinstance(row,dict): raise ValueError("Invalid filing row")
        raw=row.get("source"); dest=row.get("destination"); sha=row.get("sha256")
        src=path_for(root,raw)
        if len(Path(raw).parts)>1 and Path(raw).parts[0]!="Inbox":
            raise ValueError("Source must be a top-level PDF or an Inbox PDF: "+raw)
        if src.is_symlink() or not isinstance(sha,str) or not re.fullmatch("[0-9a-f]{64}",sha):
            raise ValueError("Invalid source or SHA-256: "+raw)
        if src in seen: raise ValueError("Repeated source: "+raw)
        seen.add(src)
        if not dest:
            actions.append(("PENDING",src,None,sha));continue
        dst=path_for(root,dest)
        if len(Path(dest).parts)!=2 or Path(dest).parts[0] not in categories or not name_pattern.fullmatch(dst.stem):
            raise ValueError("Invalid category or Year-Journal-Title filename: "+dest)
        tag=dest.casefold()
        if tag in targets and targets[tag]!=sha:raise ValueError("Two different PDFs target "+dest)
        targets[tag]=sha
        if src.exists() and (not src.is_file() or digest(src)!=sha):
            raise ValueError("Source changed: "+raw)
        if dst.exists():
            if dst.is_symlink() or not dst.is_file() or digest(dst)!=sha:raise ValueError("Destination collision: "+dest)
            status="DUPLICATE" if src.exists() else "ALREADY FILED"
        elif not src.exists(): raise ValueError("Source not found: "+raw)
        elif sha in known: status="DUPLICATE"
        else: status="MOVE";known[sha]=dst
        actions.append((status,src,known.get(sha,dst) if status=="DUPLICATE" else dst,sha))
    planned = {str(dst).casefold() for status,_,dst,_ in actions if status=="MOVE"}
    for status,_,dst,_ in actions:
        if status!="MOVE":
            continue
        match=re.search(r"[-_]SI(?:[-_ ]?\d+)?$",dst.stem,re.I)
        if match:
            main=dst.with_name(dst.stem[:match.start()]+".pdf")
            if str(main).casefold() not in planned and not main.is_file():
                raise ValueError("SI needs a matching main PDF in the same folder: "+str(dst))
    return actions


def execute(actions,digest):
    for status,src,dst,sha in actions:
        if status!="MOVE":continue
        if src.is_symlink() or digest(src)!=sha:raise ValueError("Source changed: "+str(src))
        # Windows rename refuses an existing destination. POSIX link provides the same no-clobber property.
        if os.name=="nt":
            os.rename(src,dst)
        else:
            os.link(src,dst)
            src.unlink()
