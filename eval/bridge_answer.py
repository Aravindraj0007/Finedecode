"""Write the external responder's answer for one file-bridge request.

The answer text is read from stdin, so it can be passed with a heredoc:

  python eval/bridge_answer.py 20261112-101500-ab12cd34 <<'EOF'
  {"answer_found": true, "answer": "...", "citations": [...]}
  EOF
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("request_id")
    parser.add_argument("--dir", default=os.environ.get("LLM_BRIDGE_DIR", ".eval/bridge"))
    args = parser.parse_args()
    root = Path(args.dir)
    request_path = root / "requests" / f"{args.request_id}.json"
    if not request_path.exists():
        print(f"unknown request id {args.request_id}", file=sys.stderr)
        return 1
    content = sys.stdin.buffer.read().decode("utf-8").strip()
    if json.loads(request_path.read_text(encoding="utf-8"))["json_mode"]:
        json.loads(content)  # fail loudly if JSON mode was requested and the answer is not JSON
    temp = root / "responses" / f"{args.request_id}.tmp"
    temp.write_text(json.dumps({"content": content}, ensure_ascii=False), encoding="utf-8")
    temp.rename(root / "responses" / f"{args.request_id}.json")
    print(f"answered {args.request_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
