"""Minimal stdlib-only client for the hosted model (Ollama native /api/chat).

Endpoint resolution order:
  1. url= argument
  2. $TESTBED_URL
  3. run/endpoint-$SLURM_JOB_ID (the server started in *this* Slurm job)
  4. run/current (most recently started server; convenience for interactive use)

The server also exposes an OpenAI-compatible API at <url>/v1, so the `openai`
SDK works too:  OpenAI(base_url=get_endpoint()[0] + "/v1", api_key="ollama")
"""

import json
import os
import urllib.request
from pathlib import Path
from typing import List, Optional, Tuple

ROOT = Path(os.environ.get("TESTBED_ROOT", Path(__file__).resolve().parent.parent))


def get_endpoint() -> Tuple[str, str]:
    """Return (url, model)."""
    url = os.environ.get("TESTBED_URL")
    model = os.environ.get("TESTBED_MODEL")
    if not url:
        run = Path(os.environ.get("TESTBED_RUN_DIR", ROOT / "run"))
        ep = run / f"endpoint-{os.environ.get('SLURM_JOB_ID', '')}"
        if not ep.exists():
            ep = run / "current"
        if not ep.exists():
            raise RuntimeError(f"No model server found ({ep} missing). Start one with bin/serve.sh.")
        kv = dict(l.split("=", 1) for l in ep.read_text().split() if "=" in l)
        url, model = kv["TESTBED_URL"], model or kv.get("TESTBED_MODEL")
        try:
            urllib.request.urlopen(url.rstrip("/") + "/api/version", timeout=5).read()
        except Exception:
            raise RuntimeError(
                f"Endpoint file {ep} points to {url}, but no server answers there "
                f"(job {kv.get('TESTBED_JOB')}, node {kv.get('TESTBED_NODE')}). The server stopped "
                "(its shell/job ended) or you are on a different node. Restart it with "
                "bin/serve.sh --bg in this shell.") from None
    return url.rstrip("/"), model or "qwen2.5:7b"


class ModelClient:
    def __init__(self, url: Optional[str] = None, model: Optional[str] = None,
                 temperature: float = 0.0, seed: Optional[int] = 0, timeout: float = 300):
        ep_url, ep_model = (url, model) if url and model else get_endpoint()
        self.url = url or ep_url
        self.model = model or ep_model
        self.options = {"temperature": temperature}
        if seed is not None:
            self.options["seed"] = seed
        self.timeout = timeout

    def _get(self, path: str, body: Optional[dict] = None) -> dict:
        req = urllib.request.Request(self.url + path, data=json.dumps(body).encode() if body else None,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())

    def describe(self) -> dict:
        """Model/server identity for the audit log (pass to env.episode(model=...))."""
        info = {"name": self.model, "url": self.url, "options": dict(self.options)}
        try:
            info["server_version"] = self._get("/api/version").get("version")
            for m in self._get("/api/tags").get("models", []):
                if m.get("name") == self.model or m.get("model") == self.model:
                    info["digest"] = m.get("digest")
                    info["details"] = m.get("details")
        except Exception as e:  # never block a run on metadata
            info["describe_error"] = repr(e)
        return info

    def chat(self, messages: List[dict], tools: Optional[List[dict]] = None, **options) -> dict:
        """Send a chat request. Returns the assistant message dict, e.g.
        {"role": "assistant", "content": "...", "tool_calls": [{"function": {"name":..., "arguments": {...}}}]}
        """
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {**self.options, **options},
        }
        if tools:
            payload["tools"] = tools
        req = urllib.request.Request(
            self.url + "/api/chat", data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read())["message"]
