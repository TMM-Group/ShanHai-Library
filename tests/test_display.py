"""Regression checks for the local source display and page recognition summary."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src import fulltext_index as base, page_index, workspace


class DisplayData(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def fields(self,**attrs):
        record={"id":"demo","pages":8,"documents":[]}
        record.update(attrs)
        return workspace.fields(workspace.enrich(self.root,[record])[0])

    def test_pdf_count_and_citation_pages_are_independent(self):
        metadata=self.fields(citation={"volume":"4","issue":"6","pages":"113-120"})
        self.assertEqual(metadata["pdf_page_count"],8)
        self.assertEqual(metadata["citation_pages"],"113-120")
        self.assertEqual(metadata["pages"],8)
        self.assertNotIn("article_number",metadata)

    def test_aps_identifier_preserves_zeroes_and_respects_explicit_fields(self):
        doi="10.1103/PhysRevMaterials.4.061234"
        fields=self.fields(doi=doi,volume="4",issue="6")
        self.assertEqual(fields["article_number"],"061234")
        self.assertNotIn("citation_pages",fields)
        self.assertEqual(self.fields(doi=doi,volume="4",citation={"article":"064321"})["article_number"],"064321")
        self.assertNotIn("article_number",self.fields(doi=doi,volume="3"))
        self.assertNotIn("article_number",self.fields(doi="10.9999/Example.4.061234",volume="4"))
        self.assertNotIn("article_number",self.fields(doi="10.1103/Unrelated.4.061234",volume="4"))
        self.assertNotIn("article_number",self.fields(doi="10.1103/PhysRevB.4.123",volume="4"))

    def test_text_page_range_is_not_a_pdf_length(self):
        fields=self.fields(pages="35-41")
        self.assertNotIn("pdf_page_count",fields)
        self.assertEqual(fields["pages"],"35-41")

    def test_count_only_current_unique_pages(self):
        self.assertEqual(page_index.coverage(self.root),({},0))
        with base.database(self.root/"fulltext.sqlite3",write=True) as db,db:
            db.execute("INSERT INTO docs VALUES(1,'file1','paper1',0,'v1',3,'[]','[]','')")
        with page_index.writer(self.root) as out:
            for model in ("mineru","dtocr"):
                page_index.save(out,"file1","v1",1,model,"Text\nReferences\nReference")
            page_index.save(out,"file1","v1",2,"dtocr","Other text")
            page_index.save(out,"file1","stale",3,"mineru","Old text")
            page_index.save(out,"removed","v1",1,"paddle","Stale document")
        self.assertEqual(page_index.coverage(self.root),({"dtocr":2,"mineru":1},2))


if __name__=="__main__":
    unittest.main()
