"""A service with language models that speaks the form of OpenAI, for the tests."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Mind(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, key="sk-test", answer=lambda t: "Yes.", models=("models/small-1", "text-embedding-3", "big-2")):
        super().__init__(("127.0.0.1", 0), Talk)
        self.key, self.answer, self.asked, self.fail, self.picky, self.models = key, answer, [], 0, False, models
        self.why, self.head, self.full, self.breaks = b'{"error": {"message": "no"}}', {}, {}, False      # full: {model: status}; breaks: it stops in the middle
        self.url = f"http://127.0.0.1:{self.server_address[1]}/v1"
        threading.Thread(target=self.serve_forever, daemon=True).start()


class Talk(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def out(self, code, body, kind="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        for k, v in self.server.head.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def ok(self):
        if self.server.key and self.headers.get("Authorization") != f"Bearer {self.server.key}":
            self.out(401, b'{"error": {"message": "bad api key"}}')
            return False
        return True

    def do_GET(self):
        if self.ok():
            self.out(200, json.dumps({"data": [{"id": m} for m in self.server.models]}).encode())

    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.asked.append(d)
        if not self.ok():
            return
        code = self.server.fail or self.server.full.get(d["model"])
        if code:
            return self.out(code, self.server.why)
        if self.server.picky and "temperature" in d:
            return self.out(400, b'{"error": {"message": "temperature is not supported"}}')
        t = self.server.answer(d["messages"][-1]["content"]) if self.server.answer.__code__.co_argcount == 1 else self.server.answer(d["messages"][-1]["content"], d)
        row = lambda x: "data: " + json.dumps(x) + "\n\n"
        word = lambda x: row({"choices": [{"delta": {"content": x}}]})
        if self.server.breaks:
            return self.out(200, (word(t[:len(t) // 2]) + row({"error": {"code": 502, "message": "gone"}})).encode(), "text/event-stream")
        self.out(200, ("".join(word(x) for x in ("<think>hm</think>", t[:len(t) // 2], t[len(t) // 2:])) + "data: [DONE]\n\n").encode(), "text/event-stream")
