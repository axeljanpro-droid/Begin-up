import json
import sqlite3
import hashlib
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer

DB_PATH = 'begin.db'

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, password TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS tokens (token TEXT PRIMARY KEY, user_id INTEGER)')
    c.execute('CREATE TABLE IF NOT EXISTS posts (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, content TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)')
    c.execute('CREATE TABLE IF NOT EXISTS follows (follower_id INTEGER, followee_id INTEGER, UNIQUE(follower_id, followee_id))')
    conn.commit()
    conn.close()

class Handler(BaseHTTPRequestHandler):
    def parse_json(self):
        length = int(self.headers.get('Content-Length', 0))
        if length == 0:
            return {}
        body = self.rfile.read(length)
        return json.loads(body.decode())

    def send_json(self, code, obj):
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(obj).encode())

    def auth_user(self):
        token = self.headers.get('Authorization')
        if not token:
            return None
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('SELECT user_id FROM tokens WHERE token=?', (token,))
        row = c.fetchone()
        conn.close()
        return row[0] if row else None

    def do_POST(self):
        if self.path == '/register':
            data = self.parse_json()
            password = hashlib.sha256(data.get('password', '').encode()).hexdigest()
            conn = sqlite3.connect(DB_PATH)
            try:
                c = conn.cursor()
                c.execute('INSERT INTO users(username, password) VALUES (?,?)', (data.get('username'), password))
                conn.commit()
                self.send_json(201, {})
            except sqlite3.IntegrityError:
                self.send_json(400, {'error': 'username exists'})
            finally:
                conn.close()
        elif self.path == '/login':
            data = self.parse_json()
            password = hashlib.sha256(data.get('password', '').encode()).hexdigest()
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute('SELECT id FROM users WHERE username=? AND password=?', (data.get('username'), password))
            row = c.fetchone()
            if row:
                token = secrets.token_hex(16)
                c.execute('INSERT INTO tokens(token, user_id) VALUES (?,?)', (token, row[0]))
                conn.commit()
                self.send_json(200, {'token': token})
            else:
                self.send_json(401, {'error': 'invalid credentials'})
            conn.close()
        elif self.path == '/posts':
            user_id = self.auth_user()
            if not user_id:
                self.send_json(401, {'error': 'unauthorized'})
                return
            data = self.parse_json()
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute('INSERT INTO posts(user_id, content) VALUES (?,?)', (user_id, data.get('content')))
            conn.commit()
            conn.close()
            self.send_json(201, {})
        elif self.path.startswith('/follow/'):
            user_id = self.auth_user()
            if not user_id:
                self.send_json(401, {'error': 'unauthorized'})
                return
            try:
                target_id = int(self.path.split('/')[-1])
            except ValueError:
                self.send_json(400, {'error': 'invalid id'})
                return
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute('INSERT OR IGNORE INTO follows(follower_id, followee_id) VALUES (?,?)', (user_id, target_id))
            conn.commit()
            conn.close()
            self.send_json(200, {})
        else:
            self.send_json(404, {'error': 'not found'})

    def do_GET(self):
        if self.path == '/feed':
            user_id = self.auth_user()
            if not user_id:
                self.send_json(401, {'error': 'unauthorized'})
                return
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute('SELECT followee_id FROM follows WHERE follower_id=?', (user_id,))
            ids = [row[0] for row in c.fetchall()] + [user_id]
            placeholders = ','.join('?' for _ in ids)
            if ids:
                query = f'''SELECT posts.content, posts.created_at, users.username
                            FROM posts JOIN users ON posts.user_id = users.id
                            WHERE user_id IN ({placeholders})
                            ORDER BY posts.created_at DESC'''
                c.execute(query, ids)
                feed = [{'username': row[2], 'content': row[0], 'created_at': row[1]} for row in c.fetchall()]
            else:
                feed = []
            conn.close()
            self.send_json(200, feed)
        else:
            self.send_json(404, {'error': 'not found'})

if __name__ == '__main__':
    init_db()
    server = HTTPServer(('0.0.0.0', 8000), Handler)
    print('Server running on port 8000')
    server.serve_forever()
