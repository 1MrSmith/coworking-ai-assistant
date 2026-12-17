"""Persistent SQLite vector store with normalized sparse TF-IDF vectors and cosine search."""
import collections
import json
import math
import re
import sqlite3
from pathlib import Path

STOP = set('a an the is are of to for in on at it my i you your do does can could would please what where when how and or with have has me about tell'.split())

def tokens(text):
    return [w for w in re.findall(r'[^\W_]+', text.lower()) if w not in STOP]

class VectorStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute('CREATE TABLE IF NOT EXISTS documents (id TEXT PRIMARY KEY, title TEXT NOT NULL, text TEXT NOT NULL, vector TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)')

    @staticmethod
    def _vector(words, idf):
        counts = collections.Counter(w for w in words if w in idf)
        v = {w: (1 + math.log(n))*idf[w] for w,n in counts.items()}
        norm = math.sqrt(sum(x*x for x in v.values()))
        return {w:x/norm for w,x in v.items()} if norm else {}

    def index(self, documents):
        docs = list(documents)
        if not docs or len({d['id'] for d in docs}) != len(docs):
            raise ValueError('Documents must be nonempty with unique IDs.')
        words = [tokens(d['title']+' '+d['text']+' '+d.get('tags','')+' '+d.get('tags','')) for d in docs]
        df = collections.Counter(w for ws in words for w in set(ws))
        idf = {w:math.log((1+len(docs))/(1+n))+1 for w,n in df.items()}
        with sqlite3.connect(self.path) as db:
            db.execute('DELETE FROM documents')
            db.executemany('INSERT INTO documents VALUES (?,?,?,?)', [(d['id'],d['title'],d['text'],json.dumps(self._vector(ws,idf))) for d,ws in zip(docs,words)])
            db.execute('INSERT OR REPLACE INTO metadata VALUES (?,?)',('idf',json.dumps(idf)))

    def search(self, query, k=3):
        if k < 1: raise ValueError('k must be positive')
        with sqlite3.connect(self.path) as db:
            meta = db.execute("SELECT value FROM metadata WHERE key='idf'").fetchone()
            if not meta: return []
            q = self._vector(tokens(query),json.loads(meta[0]))
            if not q: return []
            hits=[]
            for id_,title,text,vector in db.execute('SELECT id,title,text,vector FROM documents'):
                score=sum(v*q.get(w,0) for w,v in json.loads(vector).items())
                if score > 0: hits.append({'id':id_,'title':title,'text':text,'score':score})
        return sorted(hits,key=lambda h:(-h['score'],h['id']))[:k]
