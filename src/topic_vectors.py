"""Offline, bilingual TF-IDF vectors for optional related-paper retrieval."""
from array import array
from collections import Counter, defaultdict
import json
import math
import re
import sqlite3
import unicodedata
from contextlib import closing
from .search_paths import CATALOG, DATA

VECTORS = DATA/'topics.sqlite3'
WORDS = re.compile(r'[a-z0-9α-ω]{2,}|[\u3400-\u9fff]{2,}')
STOP = set('the of for on and with in by or from via as to at we are that this is an it be can how what why using use paper papers 什么 如何 哪些 研究 一些 影响 是否 有没有 文章 论文 关于 相关 通过'.split())


def terms(s):
    for word in WORDS.findall(unicodedata.normalize('NFKC',s).lower()):
        if word in STOP:
            continue
        if word[0] >= '\u3400':
            for i in range(len(word)-1):
                if word[i:i+2] not in STOP:
                    yield word[i:i+2]
        elif len(word)<42 and not word.isdecimal():
            yield word


def build_vectors():
    import hashlib
    body = CATALOG.read_bytes()
    stamp = hashlib.sha256(body).hexdigest()
    with closing(sqlite3.connect(VECTORS,timeout=15)) as con:
        con.executescript("""PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS features(word TEXT PRIMARY KEY, weight REAL, papers BLOB, scores BLOB);
        CREATE TABLE IF NOT EXISTS corpus(stamp TEXT, identifiers TEXT);""")
        if con.execute("SELECT 1 FROM corpus WHERE stamp=?", (stamp,)).fetchone():
            return
        papers = json.loads(body)
        ids = [p['id'] for p in papers]
        counts = defaultdict(lambda:(array('I'),array('f')))
        norms = [0.0]*len(ids)
        for index,p in enumerate(papers):
            title = ' '.join([p.get('title_en') or '',p.get('title_zh') or '',*p.get('tags',[])])
            tokens = Counter(terms((p.get('abstract_zh') or '')+' '+(p.get('abstract_en') or '')))
            tokens.update(terms((title+' ')*5))
            for word,count in tokens.items():
                positions,values = counts[word]
                positions.append(index)
                values.append(1+math.log(count))
        del papers
        weights = {}
        for word,(positions,values) in counts.items():
            if len(positions)>max(5,len(ids)*.48):
                continue
            weight = weights[word] = 1+math.log((1+len(ids))/(1+len(positions)))
            for i,v in zip(positions,values):
                norms[i] += (weight*v)**2
        norms = [math.sqrt(v) or 1 for v in norms]
        with con:
            con.execute("DELETE FROM features")
            con.execute("DELETE FROM corpus")
            con.execute("INSERT INTO corpus VALUES(?,?)",(stamp,json.dumps(ids)))
            for word,weight in weights.items():
                pos,values = counts[word]
                scores = array('f',(v*weight/norms[i] for i,v in zip(pos,values)))
                con.execute("INSERT INTO features VALUES(?,?,?,?)",(word,weight,pos,scores))


def related(query,limit=60):
    if not VECTORS.is_file():
        return {}
    with closing(sqlite3.connect(VECTORS.as_uri()+'?mode=ro',uri=True)) as con:
        row = con.execute('SELECT identifiers FROM corpus').fetchone()
        if not row:
            return {}
        ids = json.loads(row[0])
        scores = defaultdict(float)
        norm = 0
        for word in set(terms(query)):
            rec = con.execute("SELECT weight,papers,scores FROM features WHERE word=?",(word,)).fetchone()
            if not rec:
                continue
            idf,positions,values = rec
            norm += idf**2
            for i,x in zip(array('I',positions),array('f',values)):
                scores[i] += x*idf
        norm = math.sqrt(norm) or 1
        best = sorted(scores,key=scores.get,reverse=True)[:limit]
        return {ids[i]:round(scores[i]/norm,4) for i in best if scores[i]/norm>.045}


if __name__=='__main__':
    build_vectors()
