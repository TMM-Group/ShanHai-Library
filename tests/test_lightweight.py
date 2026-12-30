"""Local-only regression fixtures. No network calls or external PDF files."""
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from importlib.util import find_spec
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import fulltext_index as full, page_engines, grouping, library, pdf_recycle, research_store
from test_library import demo_pdf


@unittest.skipUnless(find_spec('pypdfium2') and find_spec('PIL'), 'needs PDF support')
class AutomaticOCR(unittest.TestCase):
    def test_selective_ocr_and_incremental_index(self):
        from PIL import Image
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        cat = root / 'catalog.json'
        db = root / 'fulltext.sqlite3'
        docs = []
        for name in ('scan','text'):
            path = root / (name+'.pdf')
            if name=='scan':
                with Image.open(io.BytesIO(page_engines.sample())) as image:
                    image.save(path, format='PDF')
            else:
                path.write_bytes(demo_pdf('Short title'))
            docs.append({'id':name, 'docs':[{'id':name,'role':'main','path':path.name}]})
        cat.write_text(json.dumps(docs),'utf8')
        database=full.database
        self.enterContext(patch.dict(os.environ, SHANHAI_OCR='auto', SHANHAI_TESSDATA='', TESSDATA_PREFIX=''))
        self.enterContext(patch.multiple(full,ROOT=root,DATA=root,CATALOG=cat,
            database=lambda write:database(db, write),process=lambda tasks,workers: map(full.extract,tasks)))
        def build():
            full.build(report=lambda _:None)
        with patch.object(full,'optical_text',return_value='VASP 520 eV') as ocr:
            build()
            build()
            self.assertEqual(ocr.call_count,1)
            with database(db) as con:
                self.assertEqual(con.execute("SELECT scans,recognized FROM docs WHERE doc='scan'").fetchone(), ('[1]','[1]'))
                self.assertEqual(con.execute("SELECT COUNT(*) FROM pages WHERE pages MATCH '520'").fetchone(),(1,))
            stamp=(root/'scan.pdf').stat().st_mtime_ns+10**9
            os.utime(root/'scan.pdf',ns=(stamp,stamp))
            build()
            self.assertEqual(ocr.call_count,2)
        self.assertTrue(full.needs_ocr(None,chr(0xfffd)*50))


class MergeFiles(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.root / '.shanhai'
        self.data.mkdir(parents=True)
        (self.root / 'papers').mkdir()
        self.files = {}
        def doc(k, role='main'):
            path = self.root / 'papers' / (k + '.pdf')
            contents = b'%PDF-1.7\n' + k.encode()
            path.write_bytes(contents)
            digest = hashlib.sha256(contents).hexdigest()
            self.files[digest[:20]] = path
            return dict(id=digest[:20], sha256=digest, role=role, path='papers/'+path.name)
        rows = []
        for k in ('one','two','unrelated'):
            d = doc(k)
            rows.append(dict(id=d['id'], path=d['path'], title_en=k, category='papers', added='test',
                doi='10.1000/pair' if k!='unrelated' else '10.1000/other', docs=[d]))
        si = doc('SI','si')
        rows[1]['docs'].append(si)
        self.cat = dict(papers=rows, categories=['papers'], meta={'generated_at':'r1'})
        self.catalog = self.data/'catalog.json'
        self.catalog.write_text(json.dumps(self.cat['papers']), 'utf8')
        self.store = research_store.ResearchStore(self.data)
        a,b,c = self.a,self.b,self.c = [p['id'] for p in rows]
        self.si = si['id']
        state = self.store.handle('write', {'records':{a:{'note':'original'}, b:{'note':'preprint'}}})
        self.req = dict(id=a,ids=[b],revision=state['revision'],catalogRevision=grouping.revision(rows,['papers']),deletePdf=b,confirmDelete=True)

    def action(self, op='merge-delete', **kw):
        return pdf_recycle.change(self.root,self.store,op,dict(self.req,**kw))

    def test_saved_notes_si_and_restore(self):
        state = self.action()
        self.assertFalse(self.files[self.b].exists())
        self.assertTrue(self.files[self.a].exists() and self.files[self.si].exists())
        self.assertEqual(state['versions'],{self.a:[self.b]})
        self.assertEqual(pdf_recycle.stored(self.data), {self.b})
        updated, messages = library.scan(self.root,['papers'],self.cat['papers'],{})
        self.assertEqual(messages,[])
        self.cat['papers']=updated
        self.assertFalse(any(p['docs'][0].get('missing') for p in updated))
        self.catalog.write_text(json.dumps(self.cat['papers']),'utf8')
        state = self.action('unmerge',revision=state['revision'],catalogRevision=grouping.revision(updated,['papers']))
        self.assertEqual(state['versions'],{})
        self.assertEqual(state['records'][self.b]['note'],'preprint')
        self.assertEqual(state['records'][self.a]['note'],'original')
        self.assertEqual(state['aliases'],{})
        self.assertEqual(self.files[self.b].read_bytes(),b'%PDF-1.7\ntwo')

    def test_primary_si_unrelated_stale_and_unconfirmed_rejected(self):
        for changes in (dict(deletePdf=self.a), dict(ids=[self.si],deletePdf=self.si),
                        dict(ids=[self.c],deletePdf=self.c), dict(confirmDelete=False),
                        dict(revision=0), dict(catalogRevision='old'), dict(deletePdf='../a.pdf')):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.action(**changes)
        self.assertTrue(all(f.exists() for f in self.files.values()))
        self.assertFalse(self.store.handle('state')['versions'])

    def test_rollback_if_store_fails(self):
        with patch.object(research_store, '_snapshot', side_effect=OSError('disk full')):
            with self.assertRaises(ValueError) as caught:
                self.action()
            self.assertIsInstance(caught.exception.__cause__, OSError)
        self.assertTrue(self.files[self.b].exists())
        self.assertFalse(pdf_recycle.stored(self.data))
        self.assertFalse(self.store.handle('state')['versions'])

    def test_changed_primary_and_secondary_rejected(self):
        for key in (self.a,self.b):
            original = self.files[key].read_bytes()
            self.files[key].write_bytes(b'changed')
            with self.assertRaises(ValueError):
                self.action()
            self.files[key].write_bytes(original)
        self.assertFalse(pdf_recycle.stored(self.data))

    def test_restore_does_not_overwrite(self):
        state = self.action()
        self.files[self.b].write_bytes(b'new copy')
        with self.assertRaises(ValueError):
            self.action('restore-pdf',id=self.b, revision=state['revision'])
        self.assertEqual(self.files[self.b].read_bytes(),b'new copy')
        self.assertEqual(pdf_recycle.stored(self.data),{self.b})

    def test_shared_path_rejected(self):
        self.cat['papers'][2]['docs'][0]['path']='papers/two.pdf'
        self.req['catalogRevision']=grouping.revision(self.cat['papers'],['papers'])
        self.catalog.write_text(json.dumps(self.cat['papers']),'utf8')
        with self.assertRaises(ValueError):
            self.action()
        self.assertTrue(self.files[self.b].is_file())
