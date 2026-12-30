"""Shared local search for the portable web server and DSH panel."""
from importlib.util import find_spec
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import sqlite3

from . import search_paths, workspace, pdf_recycle

ROUTES = {"/action/search/"+op for op in ("find","evidence","status","update","expand","settings","analyze","parse-info","parse-start","parse-stop","merge-delete","restore-pdf",*workspace.EXTRA)}


def launch(root,ocr=False):
    if not find_spec("pypdfium2"):
        raise ValueError("Run enable-search.cmd or install requirements-search.txt.")
    if ocr and not find_spec("rapidocr_onnxruntime"):
        from .fulltext_index import tesseract_config
        if not tesseract_config():
            raise ValueError("Install rapidocr-onnxruntime or configure Tesseract first.")
    cli = Path(__file__).resolve().parents[1]/"shanhai.py"
    args = [sys.executable,"-B","-X","utf8",str(cli),"fulltext","--library",str(root)]
    if ocr:
        args.append("--ocr")
    return subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))


class Service:
    def __init__(self,root,desktop=False):
        search_paths.use(root)
        from . import local_search
        from . import page_index
        self.root=root
        self.desktop=desktop
        self.parser=page_index.Controller(root/".shanhai",root) if desktop else None
        self.search=local_search.Search()
        self.worker=None
        self.guard=threading.Lock()

    def handle(self,op,req):
        from . import local_search, search_ai
        if not isinstance(req,dict):
            raise ValueError("Expected an object")
        try:
            data=self.root/".shanhai"
            if self.desktop and op in ("parse-info","parse-start","parse-stop","merge","unmerge","merge-delete","restore-pdf"):
                with self.guard:
                    indexing=self.worker and self.worker.poll() is None
                    if op.startswith("parse-"):
                        if op=="parse-start" and indexing:
                            raise ValueError("请先等待全文索引更新完成。")
                        return self.parser.handle(op,req)
                    if op in ("merge-delete","unmerge","restore-pdf") and (indexing or self.parser.job["running"]):
                        raise ValueError("请先等待索引和识别任务完成。")
                    state=pdf_recycle.change(self.root,workspace.store_for(data),op,req)
                    return dict(state,recycled=sorted(pdf_recycle.stored(data)),canRecycle=True)
            if op in workspace.EXTRA:
                result=workspace.service(data,op,req)
                if self.desktop and op in ("state","write") and "versions" in result:
                    result["canRecycle"]=True
                return result
            if op in ("status","update"):
                with self.guard:
                    if op=="update" and self.parser and self.parser.job["running"]:
                        raise ValueError("请先等待页面识别完成。")
                    if op=="update" and (not self.worker or self.worker.poll() is not None):
                        self.worker=launch(self.root,req.get("ocr") is True)
                    running=self.worker is not None and self.worker.poll() is None
                    status=local_search.status()
                    return dict(status,available=bool(find_spec("pypdfium2")),running=running,
                                failed=bool(self.worker and self.worker.poll()),ai=search_ai.public_settings())
            if op=="settings":
                return search_ai.save(req)
            if op=="analyze":
                return search_ai.invoke(req,deep=True)
            if op=="evidence":
                return self.search.evidence(req)
            if op in ("expand","find"):
                groups=search_ai.invoke(req)["groups"] if op=="expand" else None
                return self.search.find(req,groups)
        except sqlite3.Error:
            raise ValueError("Local index busy or unavailable. Try updating it.") from None
        raise ValueError("Unsupported search action")
