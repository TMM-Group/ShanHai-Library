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
        self.root = Path(folder.name).resolve()
        self.state = self.root / ".shanhai"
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

    def session(self, calls, excerpts=False, library=None, command=None):
        frames = [("initialize",dict(protocolVersion="2025-06-18")),("tools/list",{})]
        frames.extend(("tools/call",dict(name="shanhai_"+name,arguments=args)) for name,args in calls)
        lines = [json.dumps(dict(jsonrpc="2.0",id=i,method=m,params=p)) for i,(m,p) in enumerate(frames)]
        lines.insert(1,json.dumps(dict(jsonrpc="2.0",method="notifications/initialized")))
        entry = command or [str(APP/"shanhai.py"),"mcp","--library",str(library or self.root)]
        cmd = [sys.executable,"-B","-X","utf8",*entry]
        if excerpts:
            cmd.append("--with-excerpts")
        out = subprocess.run(cmd,input="\n".join(lines)+"\n",capture_output=True,encoding="utf8",
                             cwd=self.root,timeout=30,check=True).stdout
        self.assertNotIn("private-",out)
        packets = [json.loads(l) for l in out.splitlines()]
        self.assertEqual([p["id"] for p in packets],list(range(len(frames))))
        self.assertEqual(packets[0]["result"]["protocolVersion"],"2025-06-18")
        self.assertEqual(packets[0]["result"]["serverInfo"]["version"],"2.1.0")
        names = {item["name"].removeprefix("shanhai_") for item in packets[1]["result"]["tools"]}
        expected = {"status","search","paper","projects","saved","versions","duplicates","related"}
        self.assertEqual(names,expected | ({"page","compare"} if excerpts else set()))
        return [p["result"] for p in packets[2:]]

    def test_metadata_and_permissions(self):
        results = self.session([("search",{"query":"ferroelectric"}),("paper",{"id":self.pid}),
                                ("page",{"id":self.sid,"page":1}),("search",{"query":"paper","limit":99})])
        self.assertIn(self.pid,str(results[0]))
        self.assertIn(self.sid,str(results[1]))
        for error in results[2:]:
            self.assertTrue(error["isError"])

    def legacy(self):
        app=self.root/"shanhai-library"
        data=app/"data"
        data.mkdir(parents=True)
        files=[{"id":ident,"pdf_path":f"private-{role}.pdf"} for ident,role in
               ((self.pid,"main"),(self.sid,"si"))]
        paper=dict(id=self.pid,documents=files,title_en="Old collection",source_excerpt_en="Legacy")
        (data/"catalog.json").write_text(json.dumps({"papers":[paper]}),encoding="utf8")
        return app

    def test_public_cli_selects_catalogue_without_loading_legacy_code(self):
        app=self.legacy()
        (app/"src").mkdir()
        (app/"src"/"library_paths.py").write_text("raise AssertionError()",encoding="utf8")
        calls=[("search",{"query":"title:Old AND si:true"}),("paper",{"id":self.pid})]
        modern,paper=self.unpack(self.session(calls))
        self.assertEqual(modern["count"],0)
        self.assertEqual(paper["title_en"],"Ferroelectric")
        (self.state/"catalog.json").unlink()
        for location in [self.root,app]:
            with self.subTest(location=location):
                search,paper=self.unpack(self.session(calls,library=location))
                self.assertEqual(search["count"],1)
                self.assertEqual(paper["abstract_en"],"Legacy")
                self.assertEqual(paper["documents"][1],{"id":self.sid,"role":"si"})
        self.assertEqual(list((app/"data").iterdir()),[app/"data"/"catalog.json"])
        self.assertFalse((app/".shanhai").exists())

    def test_standalone_legacy_stdio(self):
        app=self.legacy()
        source=app/"src"
        source.mkdir()
        (source/"library_paths.py").write_text(
            "from pathlib import Path\nPROJECT=Path(__file__).resolve().parents[1]\n"
            "ROOT=PROJECT.parent\nDATA=PROJECT/'data'\nCATALOG=DATA/'catalog.json'\n",encoding="utf8")
        for name in ["mcp_server","local_search","query_language","workspace","research_store",
                     "topic_vectors","fulltext_index","page_index","page_engines","pdf_recycle","grouping"]:
            file=name+".py"
            code=(APP/"src"/file).read_text("utf8")
            if name in ["topic_vectors","fulltext_index","page_index","page_engines","pdf_recycle","grouping"]:
                code=code.replace("from .search_paths import","from library_paths import")
            (source/file).write_text(code,encoding="utf8")
        status,search=self.unpack(self.session([("status",{}),("search",{"query":"abstract:Legacy"})],
                                               command=[str(source/"mcp_server.py")]))
        self.assertEqual(status["documents"],2)
        self.assertEqual(search["papers"][0]["id"],self.pid)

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


    def fixture(self):
        from src.research_store import ResearchStore
        self.other="c"*20
        self.third="d"*20
        path=self.state/"catalog.json"
        entries=json.loads(path.read_text("utf8"))
        entries[0].update(year="2025",tags=["oxide"],doi="10.1000/abc",
                          journal_abbr="J",category="materials",processing="done")
        entries.append(dict(id=self.other,title_en="An oxide",year="2024",doi="10.1000/def",
                            tags=["oxide"],docs=[dict(id=self.other,role="main",path="private-other.pdf")]))
        entries.append(dict(id=self.third,title_en="Another preprint",year="2023",doi="10.1000/abc",
                            docs=[dict(id=self.third,role="main",path="private-v2.pdf")]))
        path.write_text(json.dumps(entries),encoding="utf8")
        store=ResearchStore(self.state)
        store.handle("write",dict(
            project=dict(id="p",name="Oxides",ids=[self.pid,self.other],note="private-project"),
            savedItem=dict(id="s",name="Recent papers",q="ferr",
                           filters=dict(cat="materials",yr="2025",journal="J",progress="done",
                                        tags=["t:oxide","s:VASP"],shelf="star",has="si",mode="quick"),
                           flags={"si":True},note="private-search"),
            glossary="ferr|Ferroelectric",
            records={self.pid:dict(note="private-reading",starred=True,software=["VASP"])}
        ))
        return store

    @staticmethod
    def unpack(results):
        return [json.loads(pkt["content"][0]["text"]) for pkt in results]

    def test_research_metadata(self):
        self.fixture()
        calls=[("projects",{}),("saved",{}),("search",{"project_id":"p"}),
               ("search",{"saved_id":"s"}),("search",{"query":"year:2024 AND tag:oxide","project_id":"p"}),
               ("search",{"query":"custom","glossary":"custom|Ferroelectric"}),
               ("paper",{"id":self.pid}),("related",{"id":self.pid}),("duplicates",{}),
               ("search",{"query":"software:VASP"}),("search",{"query":"private-reading"})]
        before={p.name:p.read_bytes() for p in self.state.iterdir() if p.is_file()}
        items=self.unpack(self.session(calls))
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.state.iterdir() if p.is_file()})
        self.assertEqual(items[0]["items"],[dict(id="p",name="Oxides",count=2)])
        self.assertEqual(items[1]["items"],[dict(id="s",name="Recent papers")])
        self.assertEqual(items[2]["count"],2)
        self.assertEqual(items[3]["papers"][0]["id"],self.pid)
        self.assertEqual(items[4]["papers"][0]["id"],self.other)
        self.assertEqual(items[5]["papers"][0]["id"],self.pid)
        self.assertEqual(items[6]["software"],["VASP"])
        self.assertTrue(any(r["id"]==self.other for r in items[7]["items"]))
        self.assertGreater(items[8]["count"],0)
        self.assertEqual(items[9]["papers"][0]["id"],self.pid)
        self.assertEqual(items[10]["count"],0)

    def test_versions(self):
        store=self.fixture()
        store.handle("merge",dict(id=self.pid,ids=[self.third]))
        versions,found=self.unpack(self.session([("versions",{"id":self.third}),
                                               ("search",{"query":"title:preprint"})]))
        self.assertEqual(versions["primary"],self.pid)
        self.assertEqual([v["id"] for v in versions["items"]],[self.pid,self.third])
        self.assertEqual(found["papers"][0]["id"],self.pid)
        self.assertEqual(found["papers"][0]["matched_id"],self.third)

    def test_deny_writes_and_comparison_unless_enabled(self):
        checks=[("compare",{"ids":[self.pid]}),("write",{}),("page",{"id":self.pid,"page":1}),
                ("search",{}),("search",{"query":"hello","glossary":"malformed"}),
                ("paper",{"id":"../invalid"}),("projects",{"limit":False})]
        self.assertTrue(all(x["isError"] for x in self.session(checks)))
        self.assertFalse((self.state/"research.sqlite3").exists())
        results=self.session([("compare",{"ids":[self.pid]}),("compare",{"ids":[self.pid,self.pid]}),
                              ("compare",{"ids":["bad"]}),("compare",{"ids":[self.pid],"ai":True})],True)
        self.assertIn(self.pid,str(results[0]))
        self.assertTrue(all(x["isError"] for x in results[1:]))

    @unittest.skipUnless(find_spec("pypdfium2"),"requires optional PDF search")
    def test_joint_evidence(self):
        subprocess.run([sys.executable,"-B",str(APP/"shanhai.py"),"fulltext","--library",str(self.root)],
                       check=True,capture_output=True,timeout=40,cwd=self.root)
        q="switching AND si:quantum"
        calls=[("search",{"query":q}),("search",{"query":q,"hit_limit":1,"hit_offset":1})]
        data=self.unpack(self.session(calls))
        self.assertEqual({h["doc"] for h in data[0]["papers"][0]["hits"]},{self.pid,self.sid})
        self.assertEqual(data[1]["papers"][0]["hit_count"],2)
        self.assertEqual(len(data[1]["papers"][0]["hits"]),1)
        self.assertNotIn("excerpt",str(data))
        self.assertIn("excerpt",str(self.session(calls,True)))
