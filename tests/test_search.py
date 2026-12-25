"""Offline search regression checks. These use synthetic papers, never real API keys."""
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src import fulltext_index as ix
from src import local_search as search
from src import search_ai as ai


class LibrarySearch(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.execute("CREATE VIRTUAL TABLE pages USING fts5(body)")
        self.docs = {1:('a','a',0,set()),2:('b','b',0,set()),3:('a','si',1,set())}
        for n,page,ref,text in [(1,1,0,'BaTiO₃ ferroelectric switching'),
                                (1,2,0,'domain wall simulated'),
                                (1,3,1,'citationmarker'),
                                (2,1,0,'polarization switching in 氮化物'),
                                (3,1,0,'supplementarymarker')]:
            self.db.execute("INSERT INTO pages(rowid,body) VALUES(?,?)",
                            (n*ix.STRIDE+page*2+ref,ix.clean(text)))

    def tearDown(self):
        self.db.close()

    def search(self,q,si=True,refs=False):
        return search.search_pages(self.db,search.parse(q),self.docs,si,refs)

    def test_phrases_and_chemistry(self):
        self.assertEqual(set(self.search("钛酸钡 极化翻转")),{'a'})
        self.assertEqual(set(self.search("BaTiO3")),{'a'})
        self.assertEqual(set(self.search("BaTiO₃")),{'a'})
        self.assertEqual(set(self.search('"polarization switching"')),{'b'})
        self.assertEqual(set(self.search("氮化物")),{'b'})
        self.assertEqual(len(self.search("BaTiO3 simulated")['a'][4]),2)
        self.assertNotIn('b',self.search("BaTiO3 氮化物"))
        self.assertFalse(self.search('BaTiO3 OR "switching" NOT * : "'))

    def test_evidence(self):
        rows = self.search('simulated')['a'][4]
        row,expr = rows[0]
        self.assertEqual(row%ix.STRIDE//2,2)
        self.assertIn('\x02simulated\x03',search.snippet(self.db,row,expr))

    def test_si_and_references(self):
        self.assertFalse(self.search('supplementarymarker',si=False))
        self.assertEqual(self.search('supplementarymarker')['a'][1],'si')
        self.assertFalse(self.search('citationmarker'))
        self.assertTrue(self.search('citationmarker',refs=True))
        parts,refs = ix.split_sections('Discussion\nReferences\n[1] Test',False)
        self.assertTrue(refs)
        self.assertEqual(parts[0],'Discussion')
        parts,refs = ix.split_sections('Supporting Information\nSI molecule',True)
        self.assertFalse(refs)
        self.assertIn('SI molecule',parts[0])
        cites = '\n'.join(f'[{i}] F. R. Jones, Test journal 12, 1255 ({2000+i})' for i in range(1,5))
        self.assertEqual(ix.split_sections('Conclusions\n'+cites,False)[0][0],'Conclusions')


class ModelAccess(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for guard in (patch.object(ai,'CONFIG',Path(temp.name)/'private.json'),
                      patch.dict(ai.os.environ,{'DEEPSEEK_API_KEY':'synthetic','MOONSHOT_API_KEY':'synthetic'},clear=True)):
            guard.start()
            self.addCleanup(guard.stop)
        ai.CACHE.clear()
        self.req=dict(provider='deepseek',model='deepseek-flash',q='钛酸钡翻转')

    def test_only_query_and_cache(self):
        with patch.object(ai,'chat',return_value='{"groups":[["BaTiO3"],["switching"]]}') as chat:
            ai.invoke(dict(self.req,items=['private text']))
            self.assertEqual(chat.call_args.args[4],self.req['q'])
            self.assertTrue(ai.invoke(self.req)['cached'])
            chat.assert_called_once()
            with self.assertRaises(ValueError):
                ai.invoke(dict(self.req,items=['private text']),deep=True)
            ai.invoke(dict(self.req,items=['approved text'],allowExcerpts=True),deep=True)
            self.assertIn('approved text',chat.call_args.args[4])
            self.assertNotIn('synthetic',json.dumps(ai.public_settings()))

    def test_invalid_model_response(self):
        with patch.object(ai,'chat',return_value='{"groups":"not an array"}'):
            with self.assertRaises(ValueError):
                ai.invoke(self.req)
        with self.assertRaises(ValueError):
            ai.save(dict(provider='unknown'))

    def test_offline_provider_envelopes(self):
        for provider in ('kimi','deepseek'):
            model = ai.PROVIDERS[provider][1]
            ai.save(dict(provider=provider,model=model))
            with patch.object(ai,'build_opener') as opener:
                response = opener.return_value.open.return_value.__enter__.return_value
                response.read.return_value = json.dumps({'choices':[{'message':{'content':'{"groups":[["test"]]}'}}]}).encode()
                self.assertEqual(ai.invoke(dict(provider=provider,model=model,q='test'))['groups'],[['test']])
                req = opener.return_value.open.call_args.args[0]
                self.assertEqual(req.full_url,ai.PROVIDERS[provider][0])
                body = json.loads(req.data)
                self.assertEqual(body['messages'][1]['content'],'test')
                self.assertNotIn('synthetic',str(body))
                self.assertEqual(body['thinking']['type'],'disabled')


if __name__=='__main__':
    unittest.main()
