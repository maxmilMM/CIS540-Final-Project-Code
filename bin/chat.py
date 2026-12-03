#!/usr/bin/env python3
"""Terminal chat with the hosted model. Plain chat only: no tools, nothing logged.

    bin/serve.sh --bg          # once, in the same Slurm job
    python3 bin/chat.py        # then chat

Options: --system "..."  --temperature 0.7
In-chat commands: /reset  /system <text>  /quit   (Ctrl-C stops a reply, Ctrl-D quits)
"""

import argparse
import json
import sys
import urllib.request
from pathlib import Path

try:
    import readline  # noqa: F401  (arrow keys + history in input())
except ImportError:
    pass

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mock_tools.client import get_endpoint  # noqa: E402


def stream_reply(url, model, messages, temperature):
    """Print the reply as it streams in and return the full text."""
    body = {"model": model, "messages": messages, "stream": True,
            "options": {"temperature": temperature}}
    req = urllib.request.Request(url + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    parts = []
    with urllib.request.urlopen(req, timeout=300) as r:
        for line in r:
            if not line.strip():
                continue
            chunk = json.loads(line)
            if chunk.get("error"):
                raise RuntimeError(chunk["error"])
            piece = chunk.get("message", {}).get("content", "")
            print(piece, end="", flush=True)
            parts.append(piece)
            if chunk.get("done"):
                break
    print()
    return "".join(parts)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--system", default="You are a helpful assistant.", help="system prompt")
    ap.add_argument("--temperature", type=float, default=0.7)
    args = ap.parse_args()

    try:
        url, model = get_endpoint()
    except RuntimeError as e:
        sys.exit(f"error: {e}")

    system = args.system
    history = []
    print(f"Chatting with {model} at {url}  (/reset, /system <text>, /quit)\n")

    while True:
        try:
            text = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text:
            continue
        if text in ("/quit", "/exit"):
            break
        if text == "/reset":
            history = []
            print("(conversation cleared)\n")
            continue
        if text.startswith("/system"):
            system = text[len("/system"):].strip() or system
            history = []
            print(f"(system prompt set, conversation cleared): {system}\n")
            continue

        history.append({"role": "user", "content": text})
        print(f"{model}> ", end="", flush=True)
        try:
            reply = stream_reply(url, model, [{"role": "system", "content": system}] + history,
                                 args.temperature)
            history.append({"role": "assistant", "content": reply})
        except KeyboardInterrupt:
            print("\n(reply stopped)")
            history.pop()
        except Exception as e:
            print(f"\nerror: {e}")
            history.pop()
        print()


if __name__ == "__main__":
    main()
