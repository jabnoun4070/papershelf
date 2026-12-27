"""A service with language models that speaks the form of OpenAI, for the tests."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Mind(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, key="sk-test", answer=lambda t: "Yes."):
        super().__init__(("127.0.0.1", 0), Talk)
        self.key, self.answer, self.asked, self.fail, self.picky = key, answer, [], 0, False
        self.url = f"http://127.0.0.1:{self.server_address[1]}/v1"
        threading.Thread(target=self.serve_forever, daemon=True).start()


class Talk(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def out(self, code, body, kind="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(body)

    def ok(self):
        if self.server.key and self.headers.get("Authorization") != f"Bearer {self.server.key}":
            self.out(401, b'{"error": {"message": "bad api key"}}')
            return False
        return True

    def do_GET(self):
        if self.ok():
            self.out(200, json.dumps({"data": [{"id": "models/small-1"}, {"id": "text-embedding-3"}, {"id": "big-2"}]}).encode())

    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.asked.append(d)
        if not self.ok():
            return
        if self.server.fail:
            return self.out(self.server.fail, b'{"error": {"message": "no"}}')
        if self.server.picky and "temperature" in d:
            return self.out(400, b'{"error": {"message": "temperature is not supported"}}')
        t = self.server.answer(d["messages"][-1]["content"])
        rows = "".join("data: " + json.dumps({"choices": [{"delta": {"content": x}}]}) + "\n\n" for x in ("<think>hm</think>", t[:len(t) // 2], t[len(t) // 2:]))
        self.out(200, (rows + "data: [DONE]\n\n").encode(), "text/event-stream")
