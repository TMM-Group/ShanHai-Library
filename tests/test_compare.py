"""End-to-end comparison tests on a disposable two-paper database. No API calls."""
from base64 import b64decode
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
from xml.etree.ElementTree import fromstring
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import comparison, search_ai


class Comparison(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.a, self.b, self.si = "a"*20, "b"*20, "c"*20
        self.rows = [
            dict(id=self.a, title_en="Switching BaTiO3", docs=[dict(id=self.a), dict(id=self.si)]),
            dict(id=self.b, title_en="Sample", docs=[dict(id=self.b)]),
        ]
        self.catalog = self.root/"catalog.json"
        self.catalog.write_text(json.dumps(self.rows), encoding="utf8")
        db = sqlite3.connect(self.root/"fulltext.sqlite3")
        try:
            db.executescript("CREATE TABLE docs(n INTEGER, doc TEXT, paper TEXT, si INTEGER, "
                             "recognized TEXT, error TEXT); CREATE TABLE pages(body TEXT);")
            db.executemany("INSERT INTO docs VALUES(?,?,?,?,?,?)",
                           [(1,self.a,self.a,0,"[]",""),(2,self.si,self.a,1,"[3]",""),(3,self.b,self.b,0,"[]","")])
            db.executemany("INSERT INTO pages(rowid,body) VALUES(?,?)",[
                (1_000_002,"BaTiO3. We used VASP with PBEsol to compute a band gap of 2.0 eV."),
                (1_000_003,"References. ABINIT was used with PW91."),
                (2_000_006,"We used a 520 eV cutoff and a 6 × 6 × 6 k-point grid in simulations at 300 K."),
                (3_000_002,"A different paper with a 3.2 eV band gap using HSE06."),
            ])
            db.commit()
        finally:
            db.close()

    def compare(self):
        return comparison.handle(self.root,"compare",dict(ids=[self.b,self.a]))["papers"]

    def test_all_selected_and_evidence(self):
        p2, p1 = self.compare()
        self.assertEqual([p2["id"],p1["id"]],[self.b,self.a])
        self.assertEqual(p2["candidates"]["gap"][0]["value"],"3.2 eV")
        self.assertNotIn("cutoff",p2["candidates"])
        items=p1["candidates"]
        self.assertEqual([x["value"] for x in items["software"]],["VASP"])
        self.assertEqual([x["value"] for x in items["temperature"]],["300 K"])
        self.assertEqual(items["material"][0]["value"],"BaTiO3")
        self.assertEqual(items["kmesh"][0]["value"],"6 × 6 × 6")
        cutoff=items["cutoff"][0]
        self.assertEqual((cutoff["doc"],cutoff["value"],cutoff["page"]),(self.si,"520 eV",3))
        self.assertTrue(cutoff["si"] and cutoff["ocr"])
        self.assertIn(cutoff["value"],cutoff["quote"])
        self.assertEqual(items["gap"][0]["value"],"2.0 eV")

    def test_adjacent_parameters_and_materials(self):
        found = {}
        text = ("Optical analysis of ZnO, GaN and BaTiO3. "
                "Calculations used a 520 eV cutoff and yielded a band gap of 2.4 eV. "
                "We simulated a 3 × 3 × 3 supercell at 300 K with a 6 × 6 × 6 k-point grid.")
        comparison._matches(text,0,1,self.a,False,False,found,"ZnO and GaN")
        self.assertEqual(set(v for v, _ in found["material"]), {"zno","gan","batio3"})
        self.assertEqual(list(found["kmesh"]),[("6 × 6 × 6",False)])
        self.assertEqual(list(found["supercell"]),[("3 × 3 × 3",False)])
        self.assertEqual(list(found["gap"]),[("2.4 ev",False)])
        self.assertEqual(list(found["cutoff"]),[("520 ev",False)])

    def test_private_catalog_and_stale_files(self):
        for row in self.rows:
            row["documents"]=row.pop("docs")
        self.rows[0]["documents"][1]["missing"]=True
        self.catalog.write_text(json.dumps(dict(papers=self.rows)),encoding="utf8")
        self.assertNotIn("cutoff",self.compare()[1]["candidates"])
        (self.root/"fulltext.sqlite3").unlink()
        self.assertEqual(self.compare()[1]["pages"],0)

    def test_selection_is_never_silently_replaced(self):
        for ids in ([], [self.a,self.a], [self.a,"x"*20], [self.a,"f"*20],
                    [format(i,"020x") for i in range(13)]):
            with self.assertRaises(ValueError):
                comparison.handle(self.root,"compare",dict(ids=ids))

    def test_ai_only_checks_approved_candidates(self):
        cand=self.compare()[1]["candidates"]["cutoff"][0]
        item=dict(id=self.a,field="cutoff",**cand)
        req=dict(provider="deepseek",model="demo",items=[item])
        with patch.object(search_ai,"config",return_value=("deepseek",{"deepseek":{"model":"demo"}})), \
             patch.object(search_ai,"credential",return_value="dummy"), \
             patch.object(search_ai,"chat",return_value='{"keep":[0]}') as chat:
            with self.assertRaises(ValueError):
                comparison.handle(self.root,"compare-ai",req)
            req["confirm"]=True
            item["quote"]="An unconfirmed 520 eV cutoff"
            with self.assertRaises(ValueError):
                comparison.handle(self.root,"compare-ai",req)
            chat.assert_not_called()
            item["quote"]=cand["quote"]
            self.assertEqual(comparison.handle(self.root,"compare-ai",req),{"keep":[0]})
            outgoing=chat.call_args.args[4]
            self.assertIn("520 eV",outgoing)
            self.assertNotIn(self.si,outgoing)
            self.assertNotIn(self.a,outgoing)
            self.assertNotIn("BaTiO3",outgoing)
            chat.return_value='{"keep":[7]}'
            with self.assertRaises(ValueError):
                comparison.handle(self.root,"compare-ai",req)

    def test_exports_are_escaped_and_no_formulas(self):
        req=dict(table=[["测量","=1+1"],["a | b","2 < 3 & 5"]],
                 evidence=[["Paper","Quote"],["A","<img>"]])
        workbook=comparison.handle(self.root,"compare-export",dict(format="xlsx",**req))
        with ZipFile(BytesIO(b64decode(workbook["base64"]))) as archive:
            for name in archive.namelist():
                fromstring(archive.read(name))
            text=archive.read("xl/worksheets/sheet1.xml").decode()
            self.assertNotIn("<f>",text)
            self.assertIn('t="inlineStr"',text)
            self.assertIn("=1+1",text)
            self.assertIn("&amp;",text)
            self.assertIn("xl/worksheets/sheet2.xml",archive.namelist())
        md=comparison.handle(self.root,"compare-export",dict(format="md",**req))
        body=b64decode(md["base64"]).decode()
        self.assertIn("a \\| b",body)
        self.assertIn("&lt;img&gt;",body)
