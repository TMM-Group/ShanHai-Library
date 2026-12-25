"""Exercise the public stdio entry point with a synthetic library."""
from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_library import demo_pdf

APP = Path(__file__).resolve().parents[1]


class MCP(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        state = self.root / ".shanhai"
        state.mkdir()
        self.pid, self.sid = "a"*20, "b"*20
        docs = []
        for did, name, body in [(self.pid,"main","switching"), (self.sid,"si","quantum")]:
            path = self.root / ("private-" + name + ".pdf")
            path.write_bytes(demo_pdf(body))
            docs.append(dict(id=did,role=name,path=path.name))
        record = dict(id=self.pid,docs=docs,title_en="Ferroelectric",note="private-note")
        (state/"catalog.json").write_text(json.dumps([record]),encoding="utf8")

    def session(self, calls, excerpts=False):
        frames = [("initialize",dict(protocolVersion="2025-06-18")),("tools/list",{})]
        frames.extend(("tools/call",dict(name="shanhai_"+name,arguments=args)) for name,args in calls)
        lines = [json.dumps(dict(jsonrpc="2.0",id=i,method=m,params=p)) for i,(m,p) in enumerate(frames)]
        lines.insert(1,json.dumps(dict(jsonrpc="2.0",method="notifications/initialized")))
        cmd = [sys.executable,"-B","-X","utf8",str(APP/"shanhai.py"),"mcp","--library",str(self.root)]
        if excerpts:
            cmd.append("--with-excerpts")
        out = subprocess.run(cmd,input="\n".join(lines)+"\n",capture_output=True,encoding="utf8",
                             cwd=self.root,timeout=30,check=True).stdout
        self.assertNotIn("private-",out)
        packets = [json.loads(l) for l in out.splitlines()]
        self.assertEqual([p["id"] for p in packets],list(range(len(frames))))
        self.assertEqual(packets[0]["result"]["protocolVersion"],"2025-06-18")
        self.assertEqual(len(packets[1]["result"]["tools"]),4 if excerpts else 3)
        return [p["result"] for p in packets[2:]]

    def test_metadata_and_permissions(self):
        results = self.session([("search",{"query":"ferroelectric"}),("paper",{"id":self.pid}),
                                ("page",{"id":self.sid,"page":1}),("search",{"query":"paper","limit":99})])
        self.assertIn(self.pid,str(results[0]))
        self.assertIn(self.sid,str(results[1]))
        for error in results[2:]:
            self.assertTrue(error["isError"])

    @unittest.skipUnless(find_spec("pypdfium2"),"requires optional PDF search")
    def test_si_and_opt_in(self):
        cmd=[sys.executable,"-B",str(APP/"shanhai.py"),"fulltext","--library",str(self.root)]
        for _ in range(2):
            subprocess.run(cmd,check=True,capture_output=True,timeout=40,cwd=self.root)
        result = self.session([("search",{"query":"quantum"}),("search",{"query":"quantum","si":False})])
        self.assertIn(self.sid,str(result[0]))
        self.assertNotIn("quantum",str(result[0]))
        self.assertNotIn(self.pid,str(result[1]))
        data = self.session([("page",{"id":self.sid,"page":1})],True)
        self.assertIn("quantum",str(data[0]))
