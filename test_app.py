import os
import threading
import time
import json
import unittest
import urllib.request
import urllib.error
from http.server import HTTPServer
from app import Handler, init_db, DB_PATH

class APITest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.path.exists(DB_PATH):
            os.remove(DB_PATH)
        init_db()
        cls.server = HTTPServer(('localhost', 8000), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever)
        cls.thread.daemon = True
        cls.thread.start()
        time.sleep(0.1)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()

    def request(self, method, path, data=None, token=None):
        url = f'http://localhost:8000{path}'
        headers = {}
        if data is not None:
            body = json.dumps(data).encode()
            headers['Content-Type'] = 'application/json'
        else:
            body = None
        if token:
            headers['Authorization'] = token
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.getcode(), json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def test_flow(self):
        status, _ = self.request('POST', '/register', {'username': 'alice', 'password': 'pwd'})
        self.assertEqual(status, 201)
        status, login = self.request('POST', '/login', {'username': 'alice', 'password': 'pwd'})
        self.assertEqual(status, 200)
        token_alice = login['token']
        status, _ = self.request('POST', '/posts', {'content': 'Hello'}, token_alice)
        self.assertEqual(status, 201)
        status, feed = self.request('GET', '/feed', token=token_alice)
        self.assertEqual(status, 200)
        self.assertEqual(len(feed), 1)
        self.assertEqual(feed[0]['content'], 'Hello')

        status, _ = self.request('POST', '/register', {'username': 'bob', 'password': 'pwd'})
        self.assertEqual(status, 201)
        status, login_bob = self.request('POST', '/login', {'username': 'bob', 'password': 'pwd'})
        token_bob = login_bob['token']
        status, _ = self.request('POST', '/posts', {'content': 'Hi from Bob'}, token_bob)
        self.assertEqual(status, 201)
        status, feed = self.request('GET', '/feed', token=token_alice)
        self.assertEqual(len(feed), 1)  # bob not followed yet
        status, _ = self.request('POST', '/follow/2', token=token_alice)
        self.assertEqual(status, 200)
        status, feed = self.request('GET', '/feed', token=token_alice)
        self.assertEqual(len(feed), 2)
        contents = [post['content'] for post in feed]
        self.assertIn('Hi from Bob', contents)
        self.assertIn('Hello', contents)

if __name__ == '__main__':
    unittest.main()
