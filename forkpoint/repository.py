"""Read bounded source snapshots from the harness-provided Git clones."""

from contextlib import contextmanager
from dataclasses import dataclass
import os
from pathlib import Path, PurePosixPath
import selectors
import stat
import subprocess
import tempfile
import time


MAX_BLOB = 64 * 1024
MAX_TREE = 2 * 1024 * 1024
MAX_SOURCES = 48
LANGUAGES = {
    ".c": "C", ".h": "C/C++", ".cc": "C++", ".cpp": "C++", ".hpp": "C++",
    ".cs": "C#", ".go": "Go",
    ".java": "Java", ".js": "JavaScript", ".mjs": "JavaScript",
    ".py": "Python", ".rs": "Rust", ".sql": "SQL", ".ts": "TypeScript",
    ".tsx": "TypeScript", ".jsx": "JavaScript", ".cjs": "JavaScript",
}
CONFIG_NAMES = {
    "dockerfile", "makefile", "package.json", "pyproject.toml", "cargo.toml",
    "go.mod", "pom.xml", "build.gradle", "build.gradle.kts", "requirements.txt",
    "cmakelists.txt", "tsconfig.json",
}
READMES = {"readme", "readme.md", "readme.rst", "readme.txt"}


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


@dataclass(frozen=True)
class FirstParentSources:
    previous_revision: str
    current_revision: str
    previous: Source | None
    current: Source | None


def _belongs_to(root, path):
    if root is None:
        return True
    return path.resolve(strict=True).is_relative_to(Path(root).resolve(strict=True))


def read_text(path, limit=512 * 1024, *, authorized_root=None):
    """Read an explicit harness input as bounded text, without following a final symlink."""
    if not isinstance(path, (str, Path)):
        return ""
    candidate = Path(path)
    if not candidate.is_absolute() or ".." in candidate.parts:
        return ""
    try:
        if not _belongs_to(authorized_root, candidate):
            return ""
        descriptor = os.open(candidate, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
                return ""
            data = stream.read(limit + 1)
            if len(data) > limit or b"\0" in data:
                return ""
            return data.decode("utf-8", errors="replace")
    except (OSError, RuntimeError, ValueError):
        return ""


def _git(view, objects, *args, limit, timeout, input_bytes=None):
    env = {
        "PATH": os.defpath + os.pathsep + os.environ.get("PATH", ""),
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_NO_REPLACE_OBJECTS": "1", "GIT_NO_LAZY_FETCH": "1",
        "GIT_ALLOW_PROTOCOL": "", "GIT_OPTIONAL_LOCKS": "0", "LC_ALL": "C",
        "GIT_OBJECT_DIRECTORY": str(objects),
    }
    if input_bytes is not None:
        completed = subprocess.run(
            ["git", "--no-pager", "--git-dir", str(view), *args],
            cwd=view, env=env, input=input_bytes, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=max(0.1, timeout), check=False,
        )
        if completed.returncode != 0:
            raise ValueError("Git could not read the repository object")
        if len(completed.stdout) > limit:
            raise ValueError("Git output exceeded the snapshot limit")
        return completed.stdout
    with subprocess.Popen(
        ["git", "--no-pager", "--git-dir", str(view), *args],
        cwd=view, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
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
    file = PurePosixPath(path)
    if file.is_absolute() or file.as_posix() != path or "\\" in path or any(
        part.startswith(".") or part.lower() in {"vendor", "node_modules", "dist"}
        for part in file.parts
    ):
        return False
    return (file.suffix.lower() in LANGUAGES or file.name.lower() in CONFIG_NAMES
            or (len(file.parts) == 1 and file.name.lower() in READMES))


def _source_order(entry):
    path, _ = entry
    file = Path(path)
    is_test = any(part.lower().startswith("test") for part in file.parts)
    is_readme = file.name.lower() in READMES
    return is_readme, is_test, file.name.lower() not in CONFIG_NAMES, len(file.parts), path


_HEX_CHARS = frozenset("0123456789abcdef")


def _object_id(value):
    return len(value) in {40, 64} and all(character in _HEX_CHARS for character in value)


def _main_revision(git):
    branches = git / "refs" / "heads"
    for path in (git, git / "refs", branches):
        if not stat.S_ISDIR(path.lstat().st_mode):
            return ""
    loose = branches / "main"
    if os.path.lexists(loose):
        return read_text(loose, 128, authorized_root=git).strip()
    packed = read_text(git / "packed-refs", 256 * 1024, authorized_root=git)
    return next((line.removesuffix(" refs/heads/main") for line in packed.splitlines()
                 if line.endswith(" refs/heads/main")), "")


def _safe_objects(objects):
    for folder in (objects, objects / "info", objects / "pack"):
        if not stat.S_ISDIR(folder.lstat().st_mode):
            return False
    if any(os.path.lexists(objects / "info" / name) for name in ("alternates", "http-alternates")):
        return False
    # The harness normally materializes one pack; bound validation of larger clones too.
    # Use os.scandir() to inspect d_type without issuing lstat() per loose object file.
    entries = 0
    with os.scandir(objects) as top_iter:
        for item in top_iter:
            if item.is_symlink():
                return False
            name = item.name
            if name not in {"pack", "info"} and (
                    len(name) != 2 or not item.is_dir(follow_symlinks=False)):
                return False
            with os.scandir(item.path) as child_iter:
                for child in child_iter:
                    entries += 1
                    if entries > 40_000 or not child.is_file(follow_symlinks=False):
                        return False
    return True


def _remaining(deadline, limit):
    if deadline is None:
        return limit
    seconds = min(limit, deadline - time.monotonic())
    if seconds <= 0:
        raise TimeoutError("Repository scan deadline reached")
    return seconds


def _snapshot(view, objects, repo, head, deadline, *, head_verified=False):
    evidence = {"type": "commit", "repo": repo["name"], "commit": head}
    if not head_verified:
        try:
            verified = _git(view, objects, "rev-parse", "--verify", f"{head}^{{commit}}",
                            limit=100, timeout=_remaining(deadline, 2)).strip().decode("ascii")
            if verified != head:
                return Snapshot()
        except (OSError, ValueError, subprocess.SubprocessError):
            return Snapshot()
    try:
        tree = _git(view, objects, "ls-tree", "-rzl", head,
                    limit=MAX_TREE, timeout=_remaining(deadline, 3))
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
        if not size.isdigit() or not 0 < int(size) <= MAX_BLOB:
            continue
        try:
            path = name.decode("utf-8")
            identifier = oid.decode("ascii")
        except UnicodeDecodeError:
            continue
        if _object_id(identifier) and path.isprintable() and _eligible(path):
            entries.append((path, identifier))

    selected = sorted(entries, key=_source_order)[:MAX_SOURCES]
    if not selected:
        return Snapshot(evidence, ())
    sources = []
    batch_input = "".join(f"{oid}\n" for _, oid in selected).encode("ascii")
    batch_limit = MAX_SOURCES * (MAX_BLOB + 128)
    try:
        stream = _git(
            view, objects, "cat-file", "--batch",
            limit=batch_limit, timeout=_remaining(deadline, 5), input_bytes=batch_input,
        )
        cursor = 0
        for path, _oid in selected:
            nl = stream.find(b"\n", cursor)
            if nl == -1:
                break
            header = stream[cursor:nl].decode("ascii", errors="replace").split()
            cursor = nl + 1
            if len(header) != 3 or header[1] != "blob" or not header[2].isdigit():
                continue
            size = int(header[2])
            raw = stream[cursor:cursor + size]
            cursor += size + 1  # trailing LF
            if len(raw) == size and size <= MAX_BLOB and b"\0" not in raw:
                try:
                    sources.append(Source(repo["name"], path, raw.decode("utf-8")))
                except UnicodeDecodeError:
                    continue
    except (OSError, ValueError, subprocess.SubprocessError):
        return Snapshot(evidence, tuple(sources))
    return Snapshot(evidence, tuple(sources))


@contextmanager
def _committed_view(repo, authorized_root, deadline):
    _remaining(deadline, 2)
    root = Path(repo["path"])
    if not root.is_absolute() or ".." in root.parts or not stat.S_ISDIR(root.lstat().st_mode):
        raise ValueError("An absolute repository directory is required")
    # The harness owns the supplied root, which may use an OS alias such as /tmp on macOS.
    root = root.resolve(strict=True)
    if not _belongs_to(authorized_root, root):
        raise ValueError("Repository is outside the authorized root")
    git = root / ".git"
    head = _main_revision(git)
    objects = git / "objects"
    if not _object_id(head) or not _safe_objects(objects):
        raise ValueError("The committed object store is unavailable")

    # Git opens only the supplied object database. Never read the candidate's
    # local Git config, alternates, remotes, filters or worktree content.
    with tempfile.TemporaryDirectory(prefix="forkpoint-git-") as temporary:
        view = Path(temporary)
        (view / "objects").mkdir()
        (view / "refs").mkdir()
        (view / "HEAD").write_text(f"{head}\n", encoding="ascii")
        if len(head) == 64:
            (view / "config").write_text(
                "[core]\nrepositoryformatversion = 1\n[extensions]\nobjectformat = sha256\n",
                encoding="ascii",
            )
        yield view, objects, head


def snapshot(repo, *, authorized_root=None, deadline=None):
    try:
        with _committed_view(repo, authorized_root, deadline) as (view, objects, head):
            return _snapshot(view, objects, repo, head, deadline)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        return Snapshot()


def _committed_file(view, objects, revision, repo_name, path, deadline):
    tree = _git(view, objects, "--literal-pathspecs", "ls-tree", "-lz", revision, "--", path,
                limit=MAX_TREE, timeout=_remaining(deadline, 3))
    meta, _, name = tree.removesuffix(b"\0").partition(b"\t")
    fields = meta.split()
    if name != path.encode("utf-8") or len(fields) != 4:
        return None
    mode, kind, oid, size = fields
    if (mode not in (b"100644", b"100755") or kind != b"blob"
            or not size.isdigit() or not 0 < int(size) <= MAX_BLOB):
        return None
    identifier = oid.decode("ascii")
    if not _object_id(identifier):
        return None
    raw = _git(view, objects, "cat-file", "blob", identifier, limit=MAX_BLOB, timeout=_remaining(deadline, 3))
    return Source(repo_name, path, raw.decode("utf-8")) if b"\0" not in raw else None


def _changed_paths_in_view(view, objects, head, deadline, *, parent=None):
    if parent is None:
        parent = _git(view, objects, "rev-parse", "--verify", f"{head}^1^{{commit}}",
                      limit=100, timeout=_remaining(deadline, 2)).strip().decode("ascii")
    if not _object_id(parent):
        return None
    raw = _git(view, objects, "diff-tree", "--no-commit-id", "--name-only", "-r", "-z", parent, head,
               limit=MAX_TREE, timeout=_remaining(deadline, 3))
    changed = frozenset(
        part.decode("utf-8")
        for part in raw.split(b"\0")
        if part and _eligible(part.decode("utf-8", errors="ignore"))
    )
    return parent, head, changed


def _committed_files_batch(view, objects, revision, repo_name, paths, deadline):
    if not paths:
        return {}
    tree = _git(view, objects, "--literal-pathspecs", "ls-tree", "-rzl", revision, "--", *paths,
                limit=MAX_TREE, timeout=_remaining(deadline, 3))
    wanted = []
    wanted_set = set(paths)
    for item in tree.split(b"\0"):
        meta, _, name = item.partition(b"\t")
        fields = meta.split()
        if len(fields) != 4:
            continue
        mode, kind, oid, size = fields
        if mode not in (b"100644", b"100755") or kind != b"blob":
            continue
        if not size.isdigit() or not 0 < int(size) <= MAX_BLOB:
            continue
        try:
            path = name.decode("utf-8")
            identifier = oid.decode("ascii")
        except UnicodeDecodeError:
            continue
        if path in wanted_set and _object_id(identifier):
            wanted.append((path, identifier))
    if not wanted:
        return {}
    batch_input = "".join(f"{oid}\n" for _, oid in wanted).encode("ascii")
    batch_limit = len(wanted) * (MAX_BLOB + 128)
    stream = _git(view, objects, "cat-file", "--batch", limit=batch_limit,
                  timeout=_remaining(deadline, 5), input_bytes=batch_input)
    result = {}
    cursor = 0
    for path, _oid in wanted:
        nl = stream.find(b"\n", cursor)
        if nl == -1:
            break
        header = stream[cursor:nl].decode("ascii", errors="replace").split()
        cursor = nl + 1
        if len(header) != 3 or header[1] != "blob" or not header[2].isdigit():
            continue
        size = int(header[2])
        raw = stream[cursor:cursor + size]
        cursor += size + 1
        if len(raw) == size and size <= MAX_BLOB and b"\0" not in raw:
            try:
                result[path] = Source(repo_name, path, raw.decode("utf-8"))
            except UnicodeDecodeError:
                continue
    return result


def snapshot_with_changed_paths(repo, *, authorized_root=None, deadline=None):
    """Read both Snapshot and first-parent changed paths inside a single _committed_view."""
    try:
        with _committed_view(repo, authorized_root, deadline) as (view, objects, head):
            snap = _snapshot(view, objects, repo, head, deadline)
            if snap.head is None:
                return snap, frozenset()
            try:
                info = _changed_paths_in_view(view, objects, head, deadline)
            except (OSError, ValueError, subprocess.SubprocessError):
                info = None
            return snap, (info[2] if info else frozenset())
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        return Snapshot(), frozenset()


def snapshot_with_history(repo, *, authorized_root=None, deadline=None):
    """Read Snapshot, changed paths, and previous Python blobs inside a single _committed_view."""
    try:
        with _committed_view(repo, authorized_root, deadline) as (view, objects, head):
            check_in = f"{head}^{{commit}}\n{head}^1^{{commit}}\n".encode("ascii")
            check_out = _git(
                view, objects, "cat-file", "--batch-check",
                limit=512, timeout=_remaining(deadline, 2), input_bytes=check_in,
            ).decode("ascii", errors="replace").splitlines()
            head_parts = check_out[0].split() if len(check_out) >= 1 else []
            if len(head_parts) != 3 or head_parts[0] != head or head_parts[1] != "commit":
                return Snapshot(), frozenset(), {}
            parent = None
            if len(check_out) >= 2:
                parent_parts = check_out[1].split()
                if len(parent_parts) == 3 and parent_parts[1] == "commit" and _object_id(parent_parts[0]):
                    parent = parent_parts[0]
            snap = _snapshot(view, objects, repo, head, deadline, head_verified=True)
            if snap.head is None or parent is None:
                return snap, frozenset(), {}
            try:
                info = _changed_paths_in_view(view, objects, head, deadline, parent=parent)
            except (OSError, ValueError, subprocess.SubprocessError):
                info = None
            if not info:
                return snap, frozenset(), {}
            parent, current_rev, changed = info
            current_py = {s.path: s for s in snap.sources if s.path.endswith(".py") and s.path in changed}
            if not current_py:
                return snap, changed, {}
            try:
                prev_py = _committed_files_batch(view, objects, parent, repo["name"], sorted(current_py), deadline)
            except (OSError, ValueError, subprocess.SubprocessError):
                prev_py = {}
            preloaded = {
                path: FirstParentSources(parent, current_rev, prev_py.get(path), current_src)
                for path, current_src in current_py.items()
            }
            return snap, changed, preloaded
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        return Snapshot(), frozenset(), {}


def first_parent_changed_paths(repo, *, authorized_root, deadline=None):
    """Return (previous_revision, current_revision, changed_paths) between main~1 and main in one Git view."""
    if authorized_root is None:
        return None
    try:
        with _committed_view(repo, authorized_root, deadline) as (view, objects, head):
            current = _git(view, objects, "rev-parse", "--verify", f"{head}^{{commit}}",
                           limit=100, timeout=_remaining(deadline, 2)).strip().decode("ascii")
            if current != head:
                return None
            return _changed_paths_in_view(view, objects, head, deadline)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        return None


def changed_paths_since(repo, base_rev, *, authorized_root, deadline=None):
    """Return (base_commit, head_commit, changed_paths) between base_rev and main in one Git view."""
    if authorized_root is None or not isinstance(base_rev, str):
        return None
    ref = base_rev.strip()
    if (
        not ref
        or len(ref) > 128
        or ref.startswith("-")
        or ".." in ref
        or any(ch.isspace() or ord(ch) < 0x20 or ord(ch) > 0x7E for ch in ref)
    ):
        return None
    try:
        with _committed_view(repo, authorized_root, deadline) as (view, objects, head):
            current = _git(view, objects, "rev-parse", "--verify", f"{head}^{{commit}}",
                           limit=100, timeout=_remaining(deadline, 2)).strip().decode("ascii")
            if current != head:
                return None
            resolved_ref = ref
            if ref == "main":
                resolved_ref = head
            elif ref.startswith(("main~", "main^")):
                resolved_ref = head + ref[4:]
            base_commit = _git(view, objects, "rev-parse", "--verify", f"{resolved_ref}^{{commit}}",
                               limit=100, timeout=_remaining(deadline, 2)).strip().decode("ascii")
            if not _object_id(base_commit):
                return None
            return _changed_paths_in_view(view, objects, head, deadline, parent=base_commit)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        return None


def first_parent_sources(repo, path, *, authorized_root, deadline=None):
    """Read one exact committed file at main and its first parent."""
    if authorized_root is None or not isinstance(path, str) or not path.isprintable() or not _eligible(path):
        return None
    try:
        with _committed_view(repo, authorized_root, deadline) as (view, objects, head):
            current = _git(view, objects, "rev-parse", "--verify", f"{head}^{{commit}}",
                           limit=100, timeout=_remaining(deadline, 2)).strip().decode("ascii")
            if current != head:
                return None
            parent = _git(view, objects, "rev-parse", "--verify", f"{head}^1^{{commit}}",
                          limit=100, timeout=_remaining(deadline, 2)).strip().decode("ascii")
            if not _object_id(parent):
                return None
            old = _committed_file(view, objects, parent, repo["name"], path, deadline)
            new = _committed_file(view, objects, head, repo["name"], path, deadline)
            return FirstParentSources(parent, head, old, new)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        return None
