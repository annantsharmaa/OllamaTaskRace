import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

import race


class Tests(unittest.TestCase):
    def setUp(self):
        self.tasks = race.validate(json.loads(race.DEFAULT.read_text(encoding='utf-8')))

    def test_exact(self):
        self.assertTrue(race.matches(self.tasks[0], ' 14\n'))
        self.assertFalse(race.matches(self.tasks[0], '14 euros'))

    def test_json_types(self):
        self.assertFalse(race.matches({'json': 1}, 'true'))
        self.assertTrue(race.matches({'json': {'a': 1, 'b': 2}}, '{"b":2,"a":1}'))
        self.assertFalse(race.matches({'json': {}}, 'bad input'))

    def test_contains(self):
        self.assertTrue(race.matches(self.tasks[2], 'LISBON 12 may'))
        self.assertFalse(race.matches(self.tasks[2], 'Lisbon'))

    def test_invalid(self):
        for bad in ([], self.tasks * 2, [dict(self.tasks[0], contains=[])],
                    [dict(self.tasks[2], contains=[''])]):
            with self.assertRaises(ValueError):
                race.validate(bad)

    def test_demo_offline(self):
        with patch('race.generate', side_effect=AssertionError):
            data = race.run(race.DEMO, self.tasks, demo=True)
        self.assertEqual(sum(r['passed'] for r in data), 3)
        self.assertTrue(all('answer' not in r and r['seconds'] is None for r in data))

    def test_error_isolation(self):
        with patch('race.generate', side_effect=[OSError('offline'), ('14', 1, 2)]):
            rows = race.run(['one', 'two'], self.tasks[:1])
        self.assertIn('error', rows[0])
        self.assertTrue(rows[1]['passed'])

    def test_http(self):
        calls = []

        class Fake(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                calls.append((self.path, body))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"done":true,"response":"14","eval_duration":500000000,"eval_count":10}')

        with HTTPServer(('127.0.0.1', 0), Fake) as server:
            thread = threading.Thread(target=server.handle_request, daemon=True)
            thread.start()
            answer, elapsed, speed = race.generate('test', 'hello', server.server_port)
            thread.join(2)
        self.assertEqual((answer, speed), ('14', 20))
        self.assertGreaterEqual(elapsed, 0)
        self.assertEqual(calls[0][0], '/api/generate')
        self.assertIs(calls[0][1]['stream'], False)
