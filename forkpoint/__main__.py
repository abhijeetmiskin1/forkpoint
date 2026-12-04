"""Serve the official stdin/stdout protocol."""

import json
import os
import sys

from . import Forkpoint


PARAMETERS = {
    "start": {"resume": dict, "repos": list, "job_description": dict,
              "build_results": list, "mode": str},
    "suggest": {},
    "asked": {"question": str},
    "record": {"candidate_answer": str},
    "notes": {},
    "report": {},
    "rank": {"job_description": dict, "reports": list},
}
MAX_REQUEST = 16 * 1024 * 1024


def _invalid_number(value):
    raise ValueError("Nonstandard JSON number")


def _request(line):
    request = json.loads(line, parse_constant=_invalid_number)
    if not isinstance(request, dict):
        raise ValueError("Expected a request object")
    method, params = request.get("method"), request.get("params")
    if not isinstance(method, str) or method not in PARAMETERS:
        raise ValueError("Unknown method or invalid parameters")
    return method, params


def main():
    options = {"enable_composition": os.environ.get("FORKPOINT_V2_COMPOSITION") == "1"}
    system = Forkpoint(**options)
    stream = sys.stdin.buffer
    while line := stream.readline(MAX_REQUEST + 1):
        if len(line) > MAX_REQUEST:
            while line and not line.endswith(b"\n"):
                line = stream.readline(MAX_REQUEST + 1)
            print('{"error":{"message":"Request exceeds the byte limit"}}', flush=True)
            continue
        if not line.strip():
            continue
        try:
            method, params = _request(line)
            if method == "start":
                system = Forkpoint(**options)
            expected = PARAMETERS[method]
            if not isinstance(params, dict) or params.keys() != expected.keys() or any(
                not isinstance(params[key], kind) for key, kind in expected.items()
            ):
                raise ValueError("Invalid parameters")
            reply = json.dumps({"result": getattr(system, method)(**params)},
                               ensure_ascii=True, allow_nan=False)
        except Exception as exc:
            error = type(exc).__name__
            print(f"Forkpoint request failed ({error})", file=sys.stderr)
            reply = json.dumps({"error": {"message": error}})
        print(reply, flush=True)


if __name__ == "__main__":
    main()
