import hashlib
from http.client import HTTPConnection
import io
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile

APP=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(APP))
from src import library as shanhai

def demo_pdf(text):
    # Minimal valid one-page PDF, made in memory; no external research data.
    stream=f"BT /F1 12 Tf 40 100 Td ({text}) Tj ET".encode()
    objects=[b"<< /Type /Catalog /Pages 2 0 R >>",b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 150] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream)} >>\nstream\n".encode()+stream+b"\nendstream"]
    data=bytearray(b"%PDF-1.4\n"); offsets=[0]
    for i,obj in enumerate(objects,1):
        offsets.append(len(data));data.extend(f"{i} 0 obj\n".encode()+obj+b"\nendobj\n")
    start=len(data);data.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for pos in offsets[1:]:data.extend(f"{pos:010d} 00000 n \n".encode())
    data.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode())
    return bytes(data)


class StudentInstall(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.app=Path(tmp.name)/"程序 with spaces"
        self.root=Path(tmp.name)/"论文 library"
        self.app.mkdir()
        for path in [APP/"shanhai.py",*APP.glob("*.cmd")]:shutil.copy(path,self.app)
        for name in ("src","templates"): shutil.copytree(APP/name,self.app/name)
        self.run_cli("configure","--library",str(self.root))
        self.state=self.root/".shanhai"
        self.category="铁电与多铁"
        self.name="2026-PRB-示例材料"
        self.contents=[demo_pdf("Sample paper"),demo_pdf("Sample SI")]
        for name,body in zip(("raw.pdf","support.pdf"),self.contents):
            (self.root/"Inbox"/name).write_bytes(body)
        self.plan=self.app/"plan.json"
        self.run_cli("inbox-template",str(self.plan))
        rows=json.loads(self.plan.read_text("utf8"))
        for row in rows["files"]:
            row["destination"]=self.category+"/"+self.name+("-SI" if "support" in row["source"] else "")+".pdf"
        self.plan.write_text(json.dumps(rows,ensure_ascii=False),"utf8")

    def run_cli(self,*args,ok=True):
        r=subprocess.run([sys.executable,str(self.app/"shanhai.py"),*args],cwd=self.app,capture_output=True,
                         encoding="utf8",env={**os.environ,"PYTHONUTF8":"1"},timeout=25)
        if ok:self.assertEqual(r.returncode,0,r.stderr)
        else:self.assertNotEqual(r.returncode,0)
        return r

    def catalog(self):
        return json.loads((self.state/"catalog.json").read_text("utf8"))

    def file(self):
        self.run_cli("file-inbox",str(self.plan))
        self.assertEqual(len(list((self.root/"Inbox").glob("*.pdf"))),2)
        self.run_cli("file-inbox",str(self.plan),"--apply")
        self.assertEqual(len(self.catalog()),1)
        self.assertEqual([d["role"] for d in self.catalog()[0]["docs"]],["main","si"])
        self.assertFalse(list((self.root/"Inbox").glob("*.pdf")))

    def test_full_cycle(self):
        self.file()
        self.run_cli("file-inbox",str(self.plan),"--apply")
        ident=self.catalog()[0]["id"]
        self.assertEqual(ident,hashlib.sha256(self.contents[0]).hexdigest()[:20])
        review=self.app/"review.json";self.run_cli("review-template",str(review))
        rows=json.loads(review.read_text("utf8"));rows["papers"][0].update(title_en="Test study",tags=["ferroelectric"],
            authors=["Doe, Jane"],software=["VASP"],evidence="Synthetic fixture p. 1",abstract_zh="示例摘要")
        review.write_text(json.dumps(rows),"utf8");self.run_cli("import-review",str(review))
        for d in self.catalog()[0]["docs"]:
            source=self.root/d["path"];source.rename(self.root/"其他与交叉"/source.name)
        self.run_cli("update")
        p,=self.catalog();self.assertEqual((p["id"],p["category"],p["authors"]),(ident,"其他与交叉",["Doe, Jane"]))
        self.assertIn("Test study",(self.root/"index.html").read_text("utf8"))
        duplicate=self.root/self.category/"copy.pdf";duplicate.write_bytes(self.contents[0])
        self.assertIn("Duplicate",self.run_cli("update").stdout);self.assertEqual(len(self.catalog()),1)
        self.assertTrue(duplicate.exists())
        for si in (False,True):
            f=io.BytesIO();shanhai.zip_selection(self.root,self.catalog(),[ident],si,f)
            with ZipFile(f) as archive:
                self.assertEqual([archive.read(n) for n in archive.namelist()],self.contents[:1+si])
        if os.name=="nt":
            r=subprocess.run(["cmd","/d","/c","update-index.cmd"],cwd=self.app,input=b"\r\n",capture_output=True,timeout=30)
            self.assertEqual(r.returncode,0,r.stdout+r.stderr)

    def test_reject_changed_source_and_collision(self):
        old=(self.root/"Inbox/support.pdf");old.write_bytes(demo_pdf("Changed"))
        self.run_cli("file-inbox",str(self.plan),"--apply",ok=False)
        self.assertTrue((self.root/"Inbox/raw.pdf").exists())
        old.write_bytes(self.contents[1]);collision=self.root/self.category/(self.name+".pdf")
        collision.write_bytes(demo_pdf("Other paper"))
        self.run_cli("file-inbox",str(self.plan),"--apply",ok=False)
        self.assertEqual(collision.read_bytes(),demo_pdf("Other paper"))

    def test_reader_arguments(self):
        self.file()
        p=self.root/self.catalog()[0]["docs"][0]["path"]
        reader=Path(sys.executable)
        with patch.object(subprocess,"Popen") as launched:
            shanhai.desktop("open",p,{"reader":str(reader)})
            launched.assert_called_once_with([str(reader),str(p)])

    def test_http_zip(self):
        self.file()
        with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
        self.run_cli("configure","--port",str(port))
        proc=subprocess.Popen([sys.executable,str(self.app/"shanhai.py"),"open","--no-browser","--no-index"],
                              cwd=self.app,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for attempt in range(50):
                try:
                    c=HTTPConnection("127.0.0.1",port,timeout=2);c.request("GET","/health")
                    if c.getresponse().read():break
                except OSError:time.sleep(.1)
                finally:c.close()
            token=json.loads((self.state/"identity.json").read_text("utf8"))["token"]
            ident=self.catalog()[0]["id"]
            for auth,code in [("",403),(token,200)]:
                c=HTTPConnection("127.0.0.1",port,timeout=5)
                c.request("POST","/action/zip",json.dumps({"ids":[ident],"si":True}),{"X-Library-Token":auth,"Origin":f"http://127.0.0.1:{port}"})
                res=c.getresponse();body=res.read();c.close();self.assertEqual(res.status,code)
                if code==200:
                    with ZipFile(io.BytesIO(body)) as z:self.assertEqual([z.read(n) for n in z.namelist()],self.contents)
        finally:
            proc.terminate();proc.wait(timeout=10)

if __name__=="__main__":unittest.main()
