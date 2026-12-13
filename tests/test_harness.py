import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import harness as h

class Fake(BaseHTTPRequestHandler):
    def do_POST(self):
        self.server.auth=self.headers.get('Authorization')
        self.server.last=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'data: {"choices":[{"delta":{"content":"Example"}}]}\n\ndata: [DONE]\n\n')
    def log_message(self,*args):pass

class Desktop(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        local=patch.dict(os.environ,SOLVEALOUD_HOME=t.name)
        local.start()
        self.addCleanup(local.stop)
        self.sample={'id':'A1','title':'Probability','pages':['alpha','beta','gamma']}
    def test_storage(self):
        h.sync(self.sample)
        self.assertEqual(h.load('A1'),self.sample['pages'])
        h.sync(dict(self.sample,pages=['omega']))
        self.assertEqual(h.load('A1'),['omega'])
        h.sync({'id':'A1','deleted':True})
        self.assertEqual(h.load('A1'),[])
        with self.assertRaises(ValueError):h.sync({'id':'invalid*','title':'','pages':['x']})
    def test_archive_remains_in_place_after_upgrade(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(Path, 'home', return_value=Path(folder)):
            old, new = Path(folder) / 'Lumen', Path(folder) / 'SolveAloud'
            with patch.dict(os.environ, LUMEN_HOME=str(old)):
                del os.environ['SOLVEALOUD_HOME']
                h.sync(self.sample)
                self.assertEqual(h.db_path(), old / 'readings.sqlite3')
                del os.environ['LUMEN_HOME']
                new.mkdir()  # An installer may already have created an empty app directory.
                self.assertEqual(h.load('A1'), self.sample['pages'])
                self.assertFalse((new / 'readings.sqlite3').exists())
                os.environ['LUMEN_HOME'] = str(old)
                os.environ['SOLVEALOUD_HOME'] = str(new)
                self.assertEqual(h.load('A1'), [])
                h.sync(dict(self.sample, pages=['New archive']))
                del os.environ['SOLVEALOUD_HOME']
                self.assertEqual(h.load('A1'), self.sample['pages'])
    def test_large(self):
        pages=['This is section number %d. '%i*100 for i in range(1,601)]
        for task in ('summary','guide','ask','translate'):
            text=h.excerpts(pages,122,task,'number')
            self.assertLessEqual(len(text),21000)
            if task in ('ask','translate'):self.assertIn('[p. 122]',text)
            else:
                self.assertIn('[p. 1]',text)
                self.assertRegex(text,r'\[p\. 5[7-9]\d\]')
    def test_pair(self):
        fake=ThreadingHTTPServer(('127.0.0.1',0),Fake)
        threading.Thread(target=fake.serve_forever,daemon=True).start()
        self.addCleanup(fake.server_close);self.addCleanup(fake.shutdown)
        engine_key='ab'*24
        b=h.start_bridge('123456781234',0,fake.server_port,engine_key=engine_key)
        self.addCleanup(b.shutdown)
        def send(url,body,auth=True):
            conn=http.client.HTTPConnection('127.0.0.1',b.server_port,timeout=3)
            try:
                conn.request('POST',url,json.dumps(body),{'Authorization':'Bearer 123456781234' if auth else ''})
                res=conn.getresponse()
                return res.status,res.read()
            finally:conn.close()
        self.assertEqual(send('/v1/reading',self.sample,False)[0],401)
        self.assertFalse(h.load('A1'))
        self.assertEqual(send('/v1/reading',self.sample)[0],200)
        for key, marker in (('solvealoud', '[[SOLVEALOUD_REQUEST]]'), ('lumen', '[[LUMEN_REQUEST]]')):
            with self.subTest(reader=key):
                payload={key:{'id':'A1','task':'translate','page':2},
                         'messages':[{'content':'SECRET'+marker+'\nStudent request: translate into Spanish'}]}
                status,body=send(h.ROUTE,payload)
                self.assertEqual(status,200)
                # Each signed Android parser accepts a single-field plan event.
                event = json.loads(body.splitlines()[0][6:])
                self.assertEqual(set(event), {key + '_plan'})
                self.assertIsInstance(event[key + '_plan']['limit'], int)
                self.assertIn(b'Example',body)
                self.assertEqual(fake.auth,'Bearer '+engine_key)
                self.assertNotIn(engine_key.encode(),body)
                prompt=fake.last['messages'][1]['content']
                self.assertNotIn('SECRET',prompt)
                self.assertIn('beta',prompt)
                self.assertNotIn('alpha',prompt)
                self.assertNotIn('gamma',prompt)
                self.assertNotIn(marker, prompt)

    def test_invalid_engine_key_never_falls_back_to_pairing_code(self):
        for key in ('','123456781234','a'*47,'b'*49,'z'*48):
            with self.assertRaises(ValueError):
                h.start_bridge('123456781234',port=0,engine_key=key)

if __name__=='__main__':unittest.main()
