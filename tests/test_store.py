"""Synthetic catalogues only. Never inspect the user's actual library."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from src.research_store import ResearchStore


class Store(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.data = Path(root.name).resolve()
        self.store = ResearchStore(self.data)
        self.catalog = self.data / "catalog.json"
        self.a = dict(id="a", doi="10.1000/one", title_en="BaTiO3 polarization switching under strain",
                      authors=["Alice A"], tags=["ferroelectric"], references=["10.1000/other"],
                      docs=[dict(id="a", path="a.pdf"), dict(id="asi", path="a-SI.pdf", role="si")])
        self.b = dict(id="b", arxiv_id="2301.10001v3", publication_doi="10.1000/ONE", journal="arXiv",
                      title_en="Polarization switching under strain in BaTiO3",
                      docs=[dict(id="b", path="b.pdf")])
        self.c = dict(id="c", doi="10.1000/other", title_en="BaTiO3 ferroelectric order",
                      authors=["Alice A"], tags=["ferroelectric"], docs=[dict(id="c", path="c.pdf")])
        self.fill([self.a, self.b, self.c])

    def fill(self, rows):
        self.catalog.write_text(json.dumps(rows), encoding="utf8")

    def op(self, name, **kwargs):
        return self.store.handle(name, kwargs)

    def test_legacy_import_is_once_and_notes_do_not_get_lost(self):
        prefs = self.data / "dsh-preferences.json"
        prefs.write_text(json.dumps({"reading": {"a": {"note":"旧笔记", "starred":True}}}), encoding="utf8")
        first = self.op("state")
        self.assertEqual(first["records"]["a"]["note"], "旧笔记")
        self.op("write", records={"a": {"note":"新笔记"}}, revision=first["revision"])
        other = ResearchStore(self.data)
        latest = other.handle("write", {"revision":first["revision"], "records":{"a":{"status":"read"}}})
        self.assertEqual(latest["records"]["a"]["note"], "新笔记")
        self.assertTrue(latest["records"]["a"]["starred"])
        with self.assertRaisesRegex(ValueError, "版本冲突"):
            self.op("write", records={"a":{"note":"stale"}}, revision=first["revision"])
        self.assertEqual(self.op("state"), latest)
        snapshot = next((self.data/"research-backups").glob("state-*.json"))
        self.assertEqual(json.loads(snapshot.read_text("utf8"))["records"]["a"]["note"], "新笔记")

    def test_projects_saved_searches_and_dictionary(self):
        q = {"id":"q", "name":"翻转", "q":"BaTiO3", "filters":{"years":[2025]}, "flags":{"si":False}}
        project = {"id":"materials", "name":"材料", "ids":["a", "c", "a"]}
        self.op("write", project=project, savedItem=q, glossary="钛酸钡|BTO|BaTiO3")
        self.op("write", project={"id":"materials","addIds":["b"],"removeIds":["a"]})
        after = ResearchStore(self.data).handle("state", {})
        self.assertEqual(after["projects"][0]["ids"], ["c", "b"])
        self.assertEqual(after["saved"], [q])
        self.assertEqual(after["glossary"], "钛酸钡|BTO|BaTiO3")
        self.assertEqual(self.op("state", brief=True), {"revision":after["revision"]})
        self.op("write", deleteProject="materials", deleteSaved="q")
        self.assertEqual(self.op("state")["saved"], [])
        self.assertEqual(self.op("state")["projects"], [])

    def test_reversible_merge_keeps_notes_and_si(self):
        original = self.catalog.read_bytes()
        self.op("write",records={"a":{"note":"journal"},"b":{"note":"preprint"}})
        candidates = self.op("duplicates")
        self.assertEqual(candidates["count"], 1)
        self.assertEqual(candidates["items"][0]["id"],"a")
        self.assertEqual(candidates["items"][0]["ids"], ["b"])
        state = self.op("merge", id="a", ids=["b"])
        self.assertEqual(state["versions"], {"a":["b"]})
        self.assertEqual(self.op("duplicates")["count"],0)
        resolved = self.op("resolve", id="b")
        self.assertEqual(resolved["primary"],"a")
        self.assertEqual(resolved["record"]["note"],"preprint")
        result = self.op("unmerge",id="b")
        self.assertEqual(result["records"]["a"]["note"],"journal")
        self.assertEqual(result["records"]["b"]["note"],"preprint")
        self.assertEqual(result["versions"],{})
        self.assertEqual(self.catalog.read_bytes(), original)

    def test_alias_private_public_and_conflicts(self):
        self.op("write", records={"a":{"note":"one"}, "b":{"note":"two"}, "c":{"note":"three"}},
                projects=[{"id":"x","name":"project","ids":["a","b","c"]}])
        self.fill({"papers":[
            dict(id="new-a", documents=[dict(id="new-a",pdf_path="moved/a.pdf")], doi="https://doi.org/10.1000/ONE"),
            dict(id="new-b", documents=[dict(id="new-b",pdf_path="moved/b.pdf")], arxiv_id="2301.10001v4"),
            dict(id="new-c", documents=[dict(id="new-c",pdf_path="c.pdf")], title_zh="其他论文",doi="10.1000/new")
        ]})
        state = self.op("state")
        self.assertEqual(state["aliases"],{"a":"new-a","b":"new-b"})
        self.assertEqual(self.op("resolve",id="a")["id"],"new-a")
        self.assertEqual(state["records"]["new-a"]["note"],"one")
        self.assertEqual(state["records"]["new-b"]["note"],"two")
        self.assertEqual(state["projects"][0]["ids"],["new-a","new-b","c"])
        self.assertNotIn("new-c",state["records"])
        self.assertEqual(state["records"]["c"]["note"],"three")

    def test_path_replacement_and_changed_title(self):
        self.op("write", records={"a":{"starred":True}})
        vanished = {**self.a, "docs":[dict(id="a",path="a.pdf",missing=True)]}
        self.fill([vanished,dict(id="z",docs=[dict(id="z",path="a.pdf")], title_en=self.a["title_en"])])
        self.assertEqual(self.op("state")["aliases"],{"a":"z"})
        self.assertEqual(self.op("resolve",id="a")["record"]["starred"],True)
        self.fill([vanished,dict(id="y",docs=[dict(id="y",path="a.pdf")], title_en="A very different title")])
        self.assertEqual(self.op("state")["aliases"],{})
        self.assertNotIn("y",self.op("state")["records"])

    def test_related_explains_reasons_and_cache_authors(self):
        self.c.pop("authors")
        self.fill([self.a, self.b, self.c])
        (self.data / "citation_metadata.json").write_text(json.dumps({"c":[[],{"authors":["Alice A"]}]}))
        result = self.op("related", id="a")
        self.assertEqual(result["items"][0]["id"],"c")
        reasons = " ".join(result["items"][0]["reasons"])
        for text in ("本文引用", "主题", "Alice A", "BaTiO3"):
            self.assertIn(text,reasons)
        self.op("merge",id="a",ids=["b"])
        self.assertEqual([x["id"] for x in self.op("related",id="a")["items"]],["c"])

    def test_indexed_references_are_resolved_read_only(self):
        with sqlite3.connect(self.data/"fulltext.sqlite3") as db:
            db.execute("CREATE TABLE docs(n INTEGER,paper TEXT,si INTEGER,error TEXT)")
            db.execute("INSERT INTO docs VALUES(2,'c',0,'')")
            db.execute("CREATE TABLE pages(body TEXT)")
            db.execute("INSERT INTO pages(rowid,body) VALUES(2000003,'Smith et al. doi:10.1000/one.')")
        db.close()
        rows = self.op("related", id="c")["items"]
        self.assertIn("本文引用", next(item["reasons"] for item in rows if item["id"]=="a"))

    def test_recent_concurrent_projects_and_entry_fields(self):
        def create(i):
            return ResearchStore(self.data).handle("write", dict(
                project={"id":str(i), "name":str(i), "ids":["a"]},
                records={str(i):{"note":str(i)}}, brief=True))
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(create, range(8)))
        result = self.op("state")
        self.assertEqual(result["revision"],8)
        self.assertEqual(len(result["projects"]),8)
        self.assertEqual(len(result["records"]),8)

    def test_similar_title_is_only_a_suggestion(self):
        other = dict(id="z",title_en=self.a["title_en"]+"s",docs=[dict(id="z",path="z.pdf")])
        self.fill([self.a,other])
        self.assertEqual(self.op("duplicates")["count"],1)
        self.assertEqual(self.op("state")["versions"],{})
        self.assertEqual(self.op("state")["aliases"],{})

    def test_readonly_never_bootstraps_or_migrates_files(self):
        ro = ResearchStore(self.data, readonly=True)
        self.assertEqual(ro.handle("state")["revision"], 0)
        self.assertTrue(ro.handle("duplicates")["items"])
        self.assertTrue(ro.handle("related", {"id":"a"})["items"])
        self.assertEqual(list(self.data.iterdir()), [self.catalog])
        with self.assertRaises(ValueError):
            ro.handle("write", {"records": {"a":{"note":"x"}}})
        self.op("write", records={"a":{"note":"saved"}})
        self.fill([dict(id="updated", doi=self.a["doi"])])
        before = {p:p.read_bytes() for p in self.data.rglob("*") if p.is_file()}
        self.assertEqual(ro.handle("resolve",{"id":"a"})["id"], "updated")
        self.assertEqual(before,{p:p.read_bytes() for p in self.data.rglob("*") if p.is_file()})

    def test_reject_malformed_writes_and_rollback(self):
        state = self.op("state")
        for req in [{"records":{"a":{"note":"abc"},"b":{"status":"bad"}}},
                    {"project":{"id":"__proto__","name":"a"}}, {"saved":[{"name":""}]},
                    {"records":{"a":{"note":123}}}]:
            with self.assertRaises(ValueError):
                self.op("write",**req)
        self.assertEqual(self.op("state"),state)
        with self.assertRaises(ValueError):
            self.op("merge",id="a",ids=["unknown"])
