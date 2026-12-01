"""Read bounded source snapshots from the harness-provided Git clones."""

import os
from dataclasses import dataclass
from pathlib import Path
import selectors
import stat
import subprocess
import time


MAX_BLOB = 64 * 1024
MAX_TREE = 2 * 1024 * 1024
MAX_SOURCES = 48
LANGUAGES = {
    ".c": "C", ".cc": "C++", ".cpp": "C++", ".cs": "C#", ".go": "Go",
    ".java": "Java", ".js": "JavaScript", ".mjs": "JavaScript",
    ".py": "Python", ".rs": "Rust", ".sql": "SQL", ".ts": "TypeScript",
    ".tsx": "TypeScript",
}
CONFIG_NAMES = {"dockerfile", "makefile", "package.json", "pyproject.toml"}


@dataclass(frozen=True)
class Source:
    repo: str
    path: str
    text: str

    def evidence(self, start, end=None):
        return {
            "type": "code", "repo": self.repo, "path": self.path,
            "start_line": start, "end_line": start if end is None else end,
        }


@dataclass(frozen=True)
class Snapshot:
    head: dict | None = None
    sources: tuple[Source, ...] = ()


def read_text(path, limit=512 * 1024):
    try:
        with Path(path).open("rb") as stream:
            return stream.read(limit).decode("utf-8", errors="replace")
    except OSError:
        return ""


def _git(root, *args, limit, timeout):
    env = {
        "PATH": os.defpath + os.pathsep + os.environ.get("PATH", ""),
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_NO_REPLACE_OBJECTS": "1", "GIT_NO_LAZY_FETCH": "1",
        "GIT_ALLOW_PROTOCOL": "", "GIT_OPTIONAL_LOCKS": "0", "LC_ALL": "C",
    }
    with subprocess.Popen(
        ["git", "-c", f"safe.directory={root}", "-c", "core.fsmonitor=false",
         "--git-dir", str(root / ".git"), *args],
        cwd=root, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as process, selectors.DefaultSelector() as ready:
        ready.register(process.stdout, selectors.EVENT_READ)
        output = bytearray()
        deadline = time.monotonic() + timeout
        try:
            while ready.select(max(0, deadline - time.monotonic())):
                chunk = os.read(process.stdout.fileno(), min(65536, limit + 1 - len(output)))
                if not chunk:
                    if process.wait(timeout=max(0, deadline - time.monotonic())):
                        raise ValueError("Git could not read the repository object")
                    return bytes(output)
                output.extend(chunk)
                if len(output) > limit:
                    raise ValueError("Git output exceeded the snapshot limit")
                if time.monotonic() >= deadline:
                    break
            raise TimeoutError("Git snapshot read timed out")
        finally:
            if process.poll() is None:
                process.kill()


def _eligible(path):
    file = Path(path)
    if file.name.lower() in CONFIG_NAMES:
        return True
    return file.suffix.lower() in LANGUAGES and not any(
        part.startswith(".") or part.lower() in {"vendor", "node_modules", "dist"}
        for part in file.parts
    )


def _source_order(entry):
    path, _ = entry
    file = Path(path)
    is_test = any(part.lower().startswith("test") for part in file.parts)
    return is_test, file.name.lower() not in CONFIG_NAMES, len(file.parts), path


def snapshot(repo):
    try:
        root = Path(repo["path"])
        if not root.is_absolute() or ".." in root.parts or not stat.S_ISDIR(root.lstat().st_mode):
            return Snapshot()
        # The harness owns the supplied root, which may use an OS alias such as /tmp on macOS.
        root = root.resolve(strict=True)
        if not stat.S_ISDIR((root / ".git").lstat().st_mode):
            return Snapshot()
        head = _git(root, "rev-parse", "--verify", "refs/heads/main^{commit}",
                    limit=100, timeout=2).strip().decode("ascii")
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        return Snapshot()

    evidence = {"type": "commit", "repo": repo["name"], "commit": head}
    try:
        tree = _git(root, "ls-tree", "-rzl", head, limit=MAX_TREE, timeout=3)
    except (OSError, ValueError, subprocess.SubprocessError):
        return Snapshot(evidence)

    entries = []
    for item in tree.split(b"\0"):
        meta, _, name = item.partition(b"\t")
        fields = meta.split()
        if len(fields) != 4:
            continue
        mode, kind, oid, size = fields
        if mode not in (b"100644", b"100755") or kind != b"blob":
            continue
        if not 0 < int(size) <= MAX_BLOB:
            continue
        try:
            path = name.decode("utf-8")
        except UnicodeDecodeError:
            continue
        if path.isprintable() and _eligible(path):
            entries.append((path, oid.decode("ascii")))

    sources = []
    deadline = time.monotonic() + 5
    for path, oid in sorted(entries, key=_source_order)[:MAX_SOURCES]:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            raw = _git(root, "cat-file", "blob", oid, limit=MAX_BLOB, timeout=remaining)
            if b"\0" not in raw:
                sources.append(Source(repo["name"], path, raw.decode("utf-8")))
        except (OSError, ValueError, subprocess.SubprocessError):
            continue
    return Snapshot(evidence, tuple(sources))
