"""Reversible file changes for the standalone reader. The client supplies IDs only."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re

if __package__:
    from . import grouping
else:
    import grouping

NAME = 'pdf-recycle'
ID = re.compile(r'[0-9a-f]{20}')


def stored(data):
    folder = Path(data) / NAME
    if not folder.exists():
        return frozenset()
    if folder.resolve() != folder.absolute() or not folder.is_dir() or grouping.redirected(folder):
        raise ValueError('回收站目录已变化，请检查本地文献库。')
    return frozenset(p.stem for p in folder.glob('*.pdf') if ID.fullmatch(p.stem))


def _validate(path, doc):
    if not path.is_file() or path.is_symlink() or path.resolve() != path or path.stat().st_nlink != 1:
        raise ValueError('PDF 缺失、已重定向或有多个硬链接，操作已取消。')
    from .library import digest as file_digest
    digest = file_digest(path)
    if digest != doc.get('sha256') or digest[:20] != doc['id']:
        raise ValueError('PDF 内容已变化，操作已取消。请先更新文献库。')


def _path(root, data, catalog, pid):
    papers = [p for p in catalog['papers'] if p['id'] == pid]
    if len(papers) != 1 or not ID.fullmatch(pid):
        raise ValueError('无效的文献标识。')
    docs = [d for d in papers[0]['docs'] if d['id'] == pid and d['role'] == 'main']
    if len(docs) != 1 or docs[0].get('missing'):
        raise ValueError('只能处理原目录中已登记的正文 PDF。')
    doc = docs[0]
    rel = Path(doc['path'])
    if (rel.anchor or '..' in rel.parts or len(rel.parts) < 2 or rel.suffix.lower() != '.pdf'
            or rel.parts[0] not in catalog['categories']
            or any(':' in bit or grouping.reserved(bit) for bit in rel.parts)):
        raise ValueError('文献路径不在已登记的分类中。')
    source = root / rel
    if source.parent.resolve() != source.parent or not source.parent.is_dir():
        raise ValueError('原文件夹已移动或重定向，请先检查目录。')
    if sum(1 for p in catalog['papers'] for d in p['docs']
           if d['id'] == pid or Path(d['path']) == rel) != 1:
        raise ValueError('此 PDF 被多个条目使用，不能删除或覆盖。')
    return source, doc


@contextmanager
def _transfer(root, data, catalog, ids, restore):
    folder = data / NAME
    folder.mkdir(exist_ok=True)
    stored(data)  # recheck links before accepting an existing directory
    moves = []
    for pid in ids:
        path, doc = _path(root, data, catalog, pid)
        slot = folder / (pid + '.pdf')
        src, dst = (slot, path) if restore else (path, slot)
        if os.path.lexists(dst):
            raise ValueError('目标已存在，未覆盖任何文件。请检查同名 PDF。')
        _validate(src, doc)
        moves.append((src, dst, doc))
    completed = []
    try:
        for src, dst, doc in moves:
            # Exclusive rename on the same volume. Never overwrite a replacement.
            grouping.no_replace(src, dst)
            completed.append((src, dst))
            _validate(dst, doc)
        yield
    except BaseException:
        for src, dst in reversed(completed):
            if os.path.lexists(src):
                raise ValueError('同名文件阻止自动回滚。原件已保留，请检查文献库回收站。')
            grouping.no_replace(dst, src)
        raise


def _candidate(store, primary, secondary):
    offset = 0
    while True:
        batch = store.handle('duplicates', {'offset': offset, 'limit': 500})
        if any({row['id'], *row['ids']} == {primary, secondary} for row in batch['items']):
            return True
        offset += len(batch['items'])
        if offset >= batch['count'] or not batch['items']:
            return False


@contextmanager
def _index_lock(data):
    path = data / 'fulltext.lock'
    if path.resolve() != path:
        raise ValueError('索引锁路径异常。')
    with path.open('a+b') as lock:
        if not lock.tell():
            lock.write(b'0')
            lock.flush()
        lock.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError('The index is busy. 请在索引完成后重试。') from exc
        yield


def change(root, store, op, req):
    """This file operation is exclusive to a writable standalone library."""
    from .library import locked
    root = root.resolve()
    data = root / '.shanhai'
    if store.readonly or data != store.data or data.resolve() != data:
        raise ValueError('无效的可写文献库。')
    try:
        with locked(root):
            grouping.recover(root)
            if op == 'merge' or (op == 'unmerge' and not stored(data)):
                return _change(root, data, store, op, req)
            with _index_lock(data):
                return _change(root, data, store, op, req)
    except OSError as exc:
        raise ValueError('Cannot move PDF. 请关闭占用它的阅读器，检查目录和回收站。') from exc


def _change(root, data, store, op, req):
    primary = req.get('id')
    if not isinstance(primary, str) or not ID.fullmatch(primary):
        raise ValueError('无效的文献标识。')
    state = store.handle('state')
    if req.get('revision', state['revision']) != state['revision']:
        raise ValueError('文献状态已更新，请刷新后再操作。')
    removed = stored(data)
    if op == 'merge':
        if primary in removed or req.get('deletePdf'):
            raise ValueError('请先恢复 PDF，再选择主版本。')
        return store.handle(op, req)
    if op == 'unmerge':
        group = next(([key, *ids] for key, ids in state['versions'].items() if primary in [key, *ids]), [])
        targets = removed.intersection(group)
        if not targets:
            return store.handle(op, req)
    elif op == 'restore-pdf':
        if primary not in removed:
            raise ValueError('回收站中没有此 PDF。')
        targets = [primary]
    elif op == 'merge-delete':
        secondary = req.get('deletePdf')
        if (not isinstance(secondary, str) or not ID.fullmatch(secondary) or primary == secondary
                or req.get('ids') != [secondary] or req.get('confirmDelete') is not True
                or {primary, secondary} & removed or not _candidate(store, primary, secondary)):
            raise ValueError('仅可在确认后删除查重候选中非主版本的正文 PDF。')
        targets = [secondary]
    else:
        raise ValueError('不支持此文件操作。')
    papers = json.loads((data / 'catalog.json').read_text('utf-8-sig'))
    groups = grouping.categories(root)
    catalog = {'papers':papers, 'categories':groups}
    if req.get('revision') != state['revision'] or req.get('catalogRevision') != grouping.revision(papers, groups):
        raise ValueError('文献目录已更新，请刷新页面后重试。')
    if op == 'merge-delete':
        _validate(*_path(root, data, catalog, primary))
    with _transfer(root, data, catalog, targets, restore=op != 'merge-delete'):
        if op == 'restore-pdf':
            # Bump the library revision so other tabs also see the restored file.
            return store.handle('write', {'revision': state['revision']})
        return store.handle('merge' if op == 'merge-delete' else 'unmerge', req)
