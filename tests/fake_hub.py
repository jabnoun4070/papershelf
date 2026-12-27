"""GitHub and Hugging Face as they answer, with invented programs, models and data."""
import hashlib
import io
import json
import urllib.error
import urllib.parse

GGUF = b"GGUF" + b"\0" * 5000
REPO = {"full_name": "ada-fern/lamps", "description": "Lamps for small harbours", "stargazers_count": 1234, "forks_count": 5, "language": "Python", "license": {"spdx_id": "MIT"}, "pushed_at": "2026-11-02T10:00:00Z", "size": 120, "default_branch": "main", "topics": ["lamps"], "archived": False, "html_url": "https://github.com/ada-fern/lamps"}
BOOK = json.dumps({"cells": [{"cell_type": "markdown", "source": ["# Lamps\n"]}, {"cell_type": "code", "source": ["import os\n", "os.remove('x')\n"], "outputs": []}], "metadata": {"kernelspec": {"language": "python"}}, "nbformat": 4, "nbformat_minor": 4})
MODEL = {"id": "ada-fern/tiny-lamp", "downloads": 5400, "likes": 12, "pipeline_tag": "text-generation", "library_name": "transformers", "tags": ["license:apache-2.0", "en", "arxiv:2401.00001"], "lastModified": "2026-10-01T00:00:00Z", "gated": False, "safetensors": {"total": 1_200_000}, "siblings": [{"rfilename": "model.safetensors", "size": 2_400_000}, {"rfilename": "tiny-q4.gguf", "size": len(GGUF), "lfs": {"size": len(GGUF), "sha256": hashlib.sha256(GGUF).hexdigest()}}, {"rfilename": "huge.gguf", "size": 9_000_000_000_000}, {"rfilename": "README.md", "size": 40}]}
DATA = {"id": "ada-fern/lamp-words", "downloads": 90, "likes": 1, "tags": ["license:cc-by-4.0", "language:fr", "task_categories:text-classification"], "lastModified": "2026-09-01T00:00:00Z", "siblings": [{"rfilename": "a.csv", "size": 900}]}


class World:
    def __init__(self):
        self.asked, self.away, self.sent, self.tag, self.heads = [], None, [], "v1.0", []

    def open(self, req, timeout=0):
        url, body = req.full_url, req.data
        self.asked.append(url)
        self.heads.append(dict(req.header_items()))
        u, q = urllib.parse.urlsplit(url), dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        if self.away:
            raise urllib.error.HTTPError(url, self.away, "no", {"X-RateLimit-Remaining": "0"} if self.away == 403 else {}, io.BytesIO(b"{}"))
        r = self.answer(u.hostname, urllib.parse.unquote(u.path), q, body)
        if r is None:
            raise urllib.error.HTTPError(url, 404, "no", {}, io.BytesIO(b"{}"))
        b = io.BytesIO(r if isinstance(r, bytes) else json.dumps(r).encode())
        b.headers, b.status = {"Content-Length": str(len(b.getvalue()))}, 200
        return b

    def answer(self, host, path, q, body):
        if host == "api.github.com":
            if path == "/search/repositories":
                return {"total_count": 1, "items": [REPO]} if "zzz" not in q["q"] else {"total_count": 0, "items": []}
            if path == "/repos/ada-fern/lamps":
                return REPO
            if path.startswith("/repos/ada-fern/lamps/git/trees/"):
                return {"tree": [{"path": "README.md", "type": "blob", "size": 30}, {"path": "nb/lamps.ipynb", "type": "blob", "size": len(BOOK)}, {"path": "nb", "type": "tree"}, {"path": "lamp.bin", "type": "blob", "size": 9}]}
            if path == "/repos/ada-fern/lamps/releases/latest":
                return {"tag_name": self.tag, "name": self.tag, "published_at": "2026-11-01T00:00:00Z"} if self.tag else None
            if path == "/user":
                return {"login": "nora"}
            if path == "/gists":
                self.sent.append(json.loads(body))
                return {"id": "abc123", "owner": {"login": "nora"}}
        if host == "raw.githubusercontent.com":
            return {"/ada-fern/lamps/main/README.md": b"# Lamps\n\n<img src=x onerror=alert(1)> Read [this](https://example.org).", "/ada-fern/lamps/main/nb/lamps.ipynb": BOOK.encode()}.get(path)
        if host == "codeload.github.com":
            return b"PK\x05\x06" + b"\0" * 18
        if host == "huggingface.co":
            if path == "/api/models":
                return [MODEL]
            if path == "/api/datasets":
                return [DATA]
            if path == "/api/models/ada-fern/tiny-lamp":
                return MODEL
            if path == "/api/datasets/ada-fern/lamp-words":
                return DATA
            if path.endswith("README.md"):
                return b"---\nlicense: mit\n---\n# Card\n\nWords."
            if path == "/api/papers/2401.00001":
                return {"id": "2401.00001", "githubRepo": "https://github.com/ada-fern/lamps"}
            if path == "/api/arxiv/2401.00001/repos":
                return {"models": [MODEL], "datasets": [DATA], "spaces": []}
            if path == "/ada-fern/tiny-lamp/resolve/main/tiny-q4.gguf":
                return GGUF
        if host == "datasets-server.huggingface.co":
            if path == "/splits":
                return {"splits": [{"dataset": "x", "config": "default", "split": "train"}]}
            if path == "/size":
                return {"size": {"splits": [{"config": "default", "split": "train", "num_rows": 130}]}}
            if path == "/rows":
                a, n = int(q["offset"]), int(q["length"])
                return {"features": [{"name": "text", "type": {"dtype": "string", "_type": "Value"}}, {"name": "label", "type": {"names": ["dim", "bright"], "_type": "ClassLabel"}}, {"name": "pic", "type": {"_type": "Image"}}], "rows": [{"row_idx": i, "row": {"text": f"=lampe {i}", "label": i % 2, "pic": {"src": "https://x/y.jpg", "height": 1, "width": 1}}, "truncated_cells": []} for i in range(a, min(130, a + n))], "num_rows_total": 130}
        return None
