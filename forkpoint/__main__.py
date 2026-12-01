"""Serve the official stdin/stdout protocol."""

import json
import sys
import traceback

from . import Forkpoint


METHODS = {
    "start", "suggest", "asked", "record", "notes", "report", "rank",
}


def main():
    system = Forkpoint()
    for line in sys.stdin.buffer:
        if not line.strip():
            continue
        try:
            request = json.loads(line)
            method = request["method"]
            if method not in METHODS:
                raise ValueError("Unknown harness method")
            reply = {"result": getattr(system, method)(**request["params"])}
        except Exception as exc:
            traceback.print_exc(file=sys.stderr)
            reply = {"error": {"message": type(exc).__name__}}
        print(json.dumps(reply, ensure_ascii=True, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
