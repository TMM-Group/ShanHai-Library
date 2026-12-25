"""Search regression tests against synthetic data only."""
from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src import local_search as engine
from src import query_language


class PaperSearch(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name).resolve()
        self.catalog=root/"catalog.json"
        self.db=root/"pages.sqlite"
        self.rows=[
            dict(id="a",title_en="Oxides and strain",year="2021",
                 tag="extra",tags=["crystal"],software=["MACE"],authors=["Doe, Jane"],
                 journal="Physical Review B",journal_abbr="PRB",doi="10.1234/a-2",
                 docs=[dict(id="main",role="main",path="Test/test.pdf"),
                       dict(id="si",role="si",path="Test/test-SI.pdf")]),
            dict(id="b",title_zh="声子",year=2023,category="热导",abstract_zh="温度依赖的张量",
                 docs=[dict(id="other",role="main",path="B.pdf")]),
            dict(id="c",title_en="Chemical phases",year="2020",doi="10.1234/a-1",
                 docs=[dict(id="third",role="main")]),
            dict(id="d",title_en="Unrelated",year="2019",docs=[dict(id="four",role="main")])]
        self.catalog.write_text(json.dumps(self.rows),encoding="utf8")
        with closing(sqlite3.connect(self.db)) as db:
            db.executescript("""CREATE VIRTUAL TABLE pages USING fts5(body);
                CREATE TABLE docs(n INTEGER PRIMARY KEY,paper TEXT,doc TEXT,si INT,
                                  recognized TEXT,error TEXT DEFAULT '');""")
            db.executemany("INSERT INTO docs(n,paper,doc,si,recognized) VALUES(?,?,?,?,?)",
                           [(1,"a","main",0,"[]"),(2,"a","si",1,"[1]"),(3,"b","other",0,"[]"),
                            (4,"c","third",0,"[]"),(5,"d","four",0,"[]")])
            pages=[(1,1,0,"BaTiO₃ composition Ca(OH)2 machine learning"),
                   (1,2,0,"BaTiO3 supercell with different size"),
                   (1,3,1,"marker"),
                   (2,1,0,"fictitiousmethod parameter"),
                   (2,2,0,"size strain BaTiO3"),
                   (3,1,0,"Ba Ti O 3 parameter fictitiousmethod"),
                   (4,1,0,"BaTiO 3 "+("intervening "*75)+"fictitiousmethod"),
                   (5,1,0,"BaTiO3"),(5,2,0,"fictitiousmethod")]
            pages.extend((1,n,0,"composition") for n in range(4,12))
            db.executemany("INSERT INTO pages(rowid,body) VALUES(?,?)",
                           [(doc*engine.STRIDE+page*2+ref,engine.clean(text))
                            for doc,page,ref,text in pages])
            db.commit()
        @contextmanager
        def database():
            with closing(sqlite3.connect(self.db)) as db:
                yield db
        for key,value in (("CATALOG",self.catalog),("DB",self.db),("database",database)):
            guard=patch.object(engine,key,value)
            guard.start()
            self.addCleanup(guard.stop)
        self.addCleanup(engine.mapping.cache_clear)
        self.addCleanup(query_language.records.cache_clear)
        self.search=engine.Search()

    def find(self,q,**kw):
        return self.search.find(dict({"q":q,"si":True},**kw))

    def ids(self,q,**kw):
        return set(self.find(q,**kw)["matches"])

    def test_joint_ranking_and_evidence(self):
        result=self.find("钛酸钡 fictitiousmethod")
        self.assertFalse(result["authoritative"])
        # Close passage, same page, same document, different files.
        self.assertEqual(sorted(result["matches"],key=result["matches"].get,reverse=True),
                         ["b","c","d","a"])
        evidence=self.search.evidence(dict(ids=["a"],key=result["key"]))["a"]
        self.assertEqual({e["doc"] for e in evidence},{"main","si"})
        self.assertTrue(any(e["si"] and e["ocr"] and e["page"]==1 for e in evidence))
        self.assertEqual(self.ids("钛酸钡 fictitiousmethod",si=False),{"b","c","d"})
        self.assertEqual(self.ids("body:BaTiO3 AND si:fictitiousmethod",si=False),{"a"})
        self.assertEqual(self.ids("marker",refs=True),{"a"})
        self.assertFalse(self.ids("marker"))

    def test_more_pages(self):
        result=self.find("composition")
        self.assertEqual(result["hitCounts"]["a"],9)
        params=dict(key=result["key"],ids=["a"])
        first=self.search.evidence(params)["a"]
        rest=self.search.evidence(dict(params,offset=5,limit=20))["a"]
        self.assertEqual(len(first),5)
        self.assertEqual(len({e["page"] for e in first+rest}),9)
        self.assertTrue(self.find("composition")["cached"])

    def test_boolean_and_fields(self):
        self.assertEqual(self.ids('title:("Oxides and strain" OR 声子) AND NOT year:2021'),{"b"})
        self.assertEqual(self.ids("title:声子 OR title:oxides AND year:2024"),{"b"})
        self.assertEqual(self.ids("(title:声子 OR title:oxides) AND year:2024"),set())
        self.assertEqual(self.ids("year:2020–2022 NOT year:2021"),{"c"})
        self.assertEqual(self.ids("year:>=2021 AND year:..2023"),{"a","b"})
        self.assertEqual(self.ids("年份:2020..2023 AND 期刊:PRB"),{"a"})
        self.assertEqual(self.ids('author:"Jane Doe" tag:crystal software:MACE'),{"a"})
        self.assertEqual(self.ids("si:yes doi:10.1234/a-2"),{"a"})
        self.assertEqual(self.ids("category:热导 abstract:张量 si:false"),{"b"})
        self.assertEqual(self.ids('NOT (year:2020-2023 OR author:Jane)'),{"d"})
        self.assertEqual(self.ids("file:test-SI"),{"a"})
        self.assertEqual(self.ids("BaTiO3 AND NOT composition"),{"b","c","d"})
        self.assertEqual(self.ids("si:parameter AND author:Doe"),{"a"})
        self.assertEqual(self.ids("Ca(OH)2"),{"a"})
        self.assertEqual(self.ids("Ca(OH)2 AND NOT si:strain"),set())

    def test_user_glossary_and_query_escaping(self):
        words="例子|fictitiousmethod\n晶胞|supercell"
        self.assertEqual(self.ids("例子 晶胞",glossary=words),{"a"})
        self.assertEqual(self.ids("例子晶胞",glossary=words),{"a"})
        self.assertFalse(self.ids('"例子"',glossary=words))
        self.assertFalse(self.ids("例子",expand=False,glossary=words))
        self.assertEqual(self.ids("BaTiO₃"),set("abcd"))
        self.assertEqual(self.ids("barium titanate"),set("abcd"))
        self.assertEqual(self.ids("domain movement",glossary="domain movement|fictitiousmethod"),set("abcd"))
        self.assertEqual(self.ids('"BaTiO3"'),{"a","d"})
        self.assertFalse(self.ids("fake",glossary='fake|word" OR "BaTiO3'))
        self.assertEqual(self.ids("title:phonon"),{"b"})
        self.assertEqual(self.ids('doi:https://doi.org/10.1234/a-2'),{"a"})

    def test_metadata_without_db(self):
        self.db.unlink()
        item=self.find("温度依赖")
        self.assertTrue(item["authoritative"])
        self.assertEqual(item["indexed"],0)
        self.assertEqual(item["metadata"],["b"])
        self.assertEqual(self.ids("year:2020-2021"),{"a","c"})
        self.assertEqual(self.ids('title:"Oxides and strain" AND si:yes'),{"a"})
        self.assertEqual(self.search.evidence(dict(ids=["b"],key=item["key"])),{})

    def test_local_catalog_and_auxiliary_meta(self):
        row=dict(id="s",title_en="Unknown",documents=[
            dict(id="main",pdf_path="subject/a.pdf",role="main"),
            dict(id="attachment",pdf_path="subject/a-SI.pdf",role="supplement")])
        self.catalog.write_text(json.dumps({"papers":[row]}),encoding="utf8")
        def save(name,value):
            self.catalog.with_name(name).write_text(json.dumps(value),encoding="utf8")
        save("citation_metadata.json",{"s":[{},{"authors":["Doe, Jane"]}]})
        save("software_evidence.json",{"attachment":{"VASP":1}})
        self.assertEqual(self.ids("author:Doe software:VASP has:si",metadataOnly=True),{"s"})
        save("software_evidence.json",{"attachment":{"LAMMPS":1}})
        self.assertEqual(self.ids("author:Doe software:VASP has:si",metadataOnly=True),set())
        self.assertEqual(self.ids("software:LAMMPS",metadataOnly=True),{"s"})

    def test_reject_invalid_syntax(self):
        for value in ('""','x AND','year:2020-2019','title:','(x OR y','x NOT )',
                      'a b c d e f g h i j k l m','"unfinished','()','x OR OR y'):
            with self.subTest(value=value),self.assertRaises(ValueError):
                self.find(value)
        with self.assertRaises(ValueError):
            self.find("term",glossary="no alternatives")
