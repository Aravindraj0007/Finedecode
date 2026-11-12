"""Print the next unanswered file-bridge request (for the external responder).

Blocks until a request without a response exists, then prints it as plain text:
an id line, the json_mode flag, and each message. Exits with "IDLE" after
--wait seconds without work, or "STOP" if <bridge>/STOP exists.

  python eval/bridge_next.py --role generator   # requests whose model != judge model
  python eval/bridge_next.py --role judge       # requests for EVAL_JUDGE_MODEL
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path


def pending(root: Path, role: str, judge_model: str) -> list[Path]:
    answered = {p.stem for p in (root / "responses").glob("*.json")}
    found = []
    for path in sorted((root / "requests").glob("*.json")):
        if path.stem in answered:
            continue
        model = json.loads(path.read_text(encoding="utf-8")).get("model")
        if (model == judge_model) == (role == "judge"):
            found.append(path)
    return found


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--role", choices=("generator", "judge"), required=True)
    parser.add_argument("--dir", default=os.environ.get("LLM_BRIDGE_DIR", ".eval/bridge"))
    parser.add_argument("--judge-model", default=os.environ.get("EVAL_JUDGE_MODEL", "claude-judge"))
    parser.add_argument("--wait", type=float, default=900)
    args = parser.parse_args()
    root = Path(args.dir)
    (root / "requests").mkdir(parents=True, exist_ok=True)
    (root / "responses").mkdir(parents=True, exist_ok=True)

    deadline = time.monotonic() + args.wait
    while time.monotonic() < deadline:
        if (root / "STOP").exists():
            print("STOP")
            return 0
        queue = pending(root, args.role, args.judge_model)
        if queue:
            request = json.loads(queue[0].read_text(encoding="utf-8"))
            print(f"REQUEST_ID: {request['id']}")
            print(f"JSON_MODE: {request['json_mode']}   MAX_TOKENS: {request['max_tokens']}   QUEUE: {len(queue)}")
            for message in request["messages"]:
                print(f"\n===== {message['role'].upper()} =====\n{message.get('content') or ''}")
            return 0
        time.sleep(2)
    print("IDLE")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
