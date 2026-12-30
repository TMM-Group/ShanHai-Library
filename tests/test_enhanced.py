"""Small synthetic fixtures. No user PDFs, online requests or model downloads."""
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src import fulltext_index as base, local_search as search
from src import page_engines as engines, page_index as pages, query_language as language


class EnhancedSearch(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.db = self.data / "fulltext.sqlite3"
        cat = self.data / "catalog.json"
        cat.write_text(json.dumps({"papers":[
            {"id":"a","title_en":"Ruthenate test","year":2024,"documents":[
                {"id":"a","pdf_path":"p.pdf"},{"id":"sup","pdf_path":"s.pdf"}]},
            {"id":"b","title_en":"nephelauxetic effect","year":2023,"documents":[
                {"id":"b","pdf_path":"b.pdf"}]}
        ]}), encoding="utf8")
        with base.database(self.db,write=True) as db, db:
            db.executemany("INSERT INTO docs VALUES(?,?,?,?,?,?, '[]','[]','')",
                [(1,"a","a",0,"v1",3),(2,"sup","a",1,"v1",1),(3,"b","b",0,"v1",2)])
            db.executemany("INSERT INTO pages(rowid,body) VALUES(?,?)",[
                (base.STRIDE+2,"phonon SrRuO 3"), (base.STRIDE+4,"othertext"),
                (2*base.STRIDE+2,"MACE"),(3*base.STRIDE+2,"unknown")])
        for name,value in (("DB",self.db),("CATALOG",cat),("database",lambda: base.database(self.db))):
            self.enterContext(patch.object(search,name,value))
        search.mapping.cache_clear()
        self.addCleanup(search.mapping.cache_clear)
        self.reader = search.Search()
        with pages.writer(self.data) as con:
            for model in ("mineru","dtocr"):
                pages.save(con,"a","v1",1,model,"VASP soft mode\n<table><td>520 eV</td></table>\n$$BaTiO_{3}$$")
            pages.save(con,"a","v1",2,"paddle","NEP\nReferences\nRefonly")
            pages.save(con,"b","old",1,"mineru","outdated")
            pages.save(con,"sup","v1",1,"paddle","appendixword")
            pages.save(con,"a","v1",3,"paddle","BibliographyOnly",True)

    def find(self,q,**opts):
        return self.reader.find({"q":q,"si":True,**opts})

    def ids(self,q,**opts):
        r=self.find(q,**opts)
        return set(r["matches"]).union(r["metadata"])

    def test_combined_and_deduplication(self):
        r=self.find("Ruthenate VASP")
        self.assertEqual(r["combined"],["a"])
        self.assertEqual(r["hitCounts"],{"a":1})
        self.assertFalse(self.ids("Ruthenate VASP",samePage=True))
        self.assertFalse(self.ids("VASP",enhanced=False))
        self.assertFalse(self.ids("VASP",metadataOnly=True))
        self.assertFalse(self.ids("outdated"))
        self.assertEqual(self.ids("钌酸锶软模",samePage=True),{"a"})
        self.assertEqual(self.ids("SrRuO₃ 软模",samePage=True),{"a"})

    def test_distant_passages(self):
        with base.database(self.db,write=True) as db,db:
            db.execute("UPDATE pages SET body=? WHERE rowid=?",
                       ("SrRuO3 "+"intermediate "*200+" soft mode",base.STRIDE+2))
        result=self.find("钌酸锶 软模",samePage=True,enhanced=False)
        proof=self.reader.evidence(dict(ids=["a"],key=result["key"]))["a"][0]["text"]
        self.assertIn("\x02SrRuO3\x03",proof)
        self.assertIn("\x02soft mode\x03",proof)
        self.assertLess(len(proof),420)

    def test_pdf_control_characters(self):
        body="\x02artifact "+"gap "*940+"\x02SrRuO3\x03"+" gap"*110+" soft mode"
        with base.database(self.db,write=True) as db,db:
            db.execute("UPDATE pages SET body=? WHERE rowid=?",(body,base.STRIDE+2))
        for q,count in (("body:SrRuO3",1),("SrRuO3 软模",2)):
            result=self.find(q,samePage=True,enhanced=False)
            text=self.reader.evidence(dict(ids=["a"],key=result["key"]))["a"][0]["text"]
            self.assertEqual(text.count("\x02"),count)
            self.assertEqual(text.count("\x03"),count)
            self.assertIn("\x02SrRuO3\x03",text)
            self.assertNotIn("artifact",text)

    def test_boolean_scope(self):
        q="body:VASP AND si:MACE"
        self.assertEqual(self.ids(q),{"a"})
        self.assertFalse(self.ids(q,samePage=True))
        self.assertFalse(self.ids("appendixword",si=False))
        self.assertEqual(self.ids("si:appendixword"),{"a"})
        self.assertTrue(self.ids("VASP AND NEP"))
        self.assertFalse(self.ids("VASP AND NEP",samePage=True))
        self.assertFalse(self.ids("phonon NOT NEP",samePage=True))
        self.assertEqual(self.ids("year:2024 AND (phonon OR othertext) AND VASP",samePage=True),{"a"})
        self.assertFalse(self.ids("title:NEP"))
        self.assertEqual(self.ids("NEP"),{"a"})
        for word in ("Refonly","BibliographyOnly"):
            self.assertFalse(self.ids(word))
            self.assertEqual(self.ids(word,refs=True),{"a"})

    def test_fields_evidence_and_refresh(self):
        q='table:"520 eV" AND 公式:BaTiO₃ AND phonon'
        result=self.find(q,samePage=True)
        self.assertEqual(result["hitCounts"],{"a":1})
        query={"key":result["key"],"ids":["a"]}
        item,=self.reader.evidence(query)["a"]
        self.assertEqual((item["doc"],item["page"],item["engines"]),("a",1,["MinerU"]))
        for term in ("520 eV","BaTiO3","phonon"):
            self.assertIn(term,item["text"])
        self.assertFalse(self.ids("formula:VASP"))
        self.assertFalse(self.ids("table:phonon"))
        self.assertFalse(self.ids(q,enhanced=False))
        with pages.writer(self.data) as db:
            self.assertFalse(pages.save(db,"a","v1",1,"mineru",""))
            pages.save(db,"a","v1",1,"mineru","replacement")
        self.assertEqual(self.ids("replacement"),{"a"})
        with self.assertRaisesRegex(ValueError,"重新搜索"):
            self.reader.evidence(query)
        self.assertEqual(self.ids(q),{"a"})   # DT-OCR copy is still available.
        with base.database(self.db,write=True) as db,db:
            db.execute("UPDATE docs SET stamp='v2' WHERE doc='a'")
        self.assertFalse(self.ids(q))
        self.assertFalse(self.ids("replacement"))

    def test_unreadable_enhancement(self):
        (self.data / pages.NAME).write_bytes(b"unreadable")
        self.assertTrue(self.find("phonon")["enhancedWarning"])
        self.assertEqual(self.ids("phonon"),{"a"})
        self.assertFalse(self.find("phonon",enhanced=False)["enhancedWarning"])

    def test_missing_enhancement(self):
        (self.data / pages.NAME).unlink()
        self.assertFalse(self.find("phonon")["enhanced"])
        self.assertEqual(self.ids("phonon"),{"a"})
        self.assertFalse(self.ids("formula:BaTiO3"))


class ProtocolTests(unittest.TestCase):
    def test_markup(self):
        raw=r"$$\mathrm{BaTiO}_{3}$$"+"\n|VASP|520 eV|\n|---|---|\n"
        body,table,formula=engines.sections(raw)
        self.assertEqual(formula,"BaTiO3")
        self.assertIn("520 eV",table)
        self.assertIn("BaTiO3",body)
        self.assertEqual(language.normalize(r"SrRuO_{3}"),"SrRuO3")
        self.assertEqual(language.normalize(r"\ce{SrRuO3}"),"SrRuO3")
        self.assertEqual(language.normalize(r"BaTiO\(3\)"),"BaTiO3")
        body,_,formula=engines.sections(r"BaTiO\(3\) and \[E=kx^{2}\]")
        self.assertIn("BaTiO3",body)
        self.assertEqual(formula,"E=kx^2")

    def test_responses(self):
        data=io.BytesIO()
        with ZipFile(data,"w") as z:
            z.writestr("page/markdown.md","MinerU response")
            z.writestr("ignored/figure.png",b"test")
        self.assertEqual(engines.unpack("mineru",data.getvalue()),"MinerU response")
        dt={"pages":[{"blocks":[{"type":"formula","content":"E=mc^2"},
                                {"type":"table","content":"<fcel>ENCUT<fcel>520"}]}]}
        _,table,math=engines.sections(engines.unpack("dtocr",json.dumps(dt).encode()))
        self.assertIn("ENCUT 520",table)
        self.assertIn("E=mc^2",math)
        pd={"result":{"layoutParsingResults":[{"markdown":{"text":"recognized"}}]}}
        self.assertEqual(engines.unpack("paddle",json.dumps(pd).encode()),"recognized")
        for engine in engines.PORTS:
            with self.assertRaises(engines.EngineError):
                engines.unpack(engine,b"not a document")

    def test_loopback_only(self):
        for port in (True,80,18765,18766,65536,"https://example.invalid"):
            with self.assertRaises(engines.EngineError):
                engines.settings("paddle",port)
        with patch.object(engines.http.client,"HTTPConnection") as client:
            client.return_value.getresponse.return_value.__enter__.return_value.status=302
            with self.assertRaisesRegex(engines.EngineError,"HTTP 302"):
                engines.request("paddle",8081,b"test")
            client.assert_called_once_with("127.0.0.1",8081,timeout=4)
            self.assertEqual(client.return_value.request.call_args.args[:2],("POST","/layout-parsing"))

    def test_input(self):
        self.assertEqual(pages.parse_range("1, 3-5，4"),{1,3,4,5})
        self.assertIsNone(pages.parse_range(""))
        for item in ("0","-3","4-2","1,","1-9000","a.pdf"):
            with self.assertRaises(ValueError):
                pages.parse_range(item)
        with self.assertRaises(ValueError):
            pages.Controller().handle("parse-start",{"scope":"papers","ids":["file.pdf"],"engine":"mineru"})


if __name__ == "__main__":
    unittest.main()
