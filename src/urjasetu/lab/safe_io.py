"""Safe result writer: exclusive create, atomic publication, protected-path refusal (harness_fp).

Stage 4 v1.3, REQ-PROV-02/REQ-PROV-04; hardened in Stage 5B (F-03, F-04, F-08). There is no overwrite flag, no force
flag and no environment bypass.

Protected paths
    Protected roots come from a built-in minimum set plus the version-controlled ``protected_paths.txt`` at the
    repository root (an entry can only ever ADD protection). A target is refused if it is, or lies inside, a protected
    root, by three independent checks:

    1. raw ``..`` segments are refused outright;
    2. a case-folded comparison of resolved real paths (catches ``DOCS/results`` on a case-insensitive filesystem and
       symlinks into a protected root; on a case-sensitive filesystem it may over-refuse a sibling that differs only in
       case, which is the safe direction);
    3. filesystem identity: the ``(st_dev, st_ino)`` of the target and of every existing ancestor is compared with the
       identity of every existing protected root (catches case variants, Unicode-normalisation variants, symlinks and
       bind mounts, independently of how the path is spelled).

Checkout boundary (Stage 5J, N-02)
    One repository can have several checkouts (the main working tree and linked ``git worktree`` checkouts). A write
    launched from one checkout may go to that checkout (outside its protected roots) or outside EVERY checkout of the
    repository, never into another checkout of it (not even an unprotected directory such as its ``runs/``) and never
    into the repository's git directory. The checkouts are discovered from git's own metadata (``checkout_boundary``);
    the deepest checkout containing a target owns it, decided both by case-folded real path and by filesystem identity
    of the target's ancestors, so nested worktrees, symlinks (including a symlinked ``runs/``), relative paths resolved
    from another checkout's directory and case variants are all handled. If a ``.git`` exists but cannot be resolved
    (malformed pointer, missing git directory, unreadable worktree list), EVERY write is refused
    (``RepositoryIdentityError``). A tree with no ``.git`` at all (an installed copy, a container image) is its own
    boundary.

Race resistance (what is and is not claimed)
    Directories are opened and created relative to verified directory DESCRIPTORS. The deepest existing ancestor is
    opened and its identity chain is checked by walking ``..`` from the open descriptor up to ``/`` (no path strings).
    Each missing component is created with ``mkdir(dir_fd=parent)`` and opened with ``O_NOFOLLOW``. Swapping a path
    component for a symlink after the check therefore cannot redirect a write: the write goes to the directory that
    was verified. Nothing is ever created inside a protected root, and a refused request creates nothing at all.
    Not claimed: protection against a local attacker who renames a protected root itself while a write is in
    progress, or support for filesystems without hard links (``write_new_file`` publishes with ``link``).

Publication (never overwrite; never expose a partial result)
    * ``SafeDir``: files are written into a hidden staging directory ``.partial-<name>-<hex>`` with
      ``O_CREAT|O_EXCL|O_NOFOLLOW`` relative to its descriptor and fsync'ed, then completed by ``MANIFEST.json``
      (SHA-256 of every file, ``"complete": true``) and published by ONE ``rename`` to the final name. A failure removes
      what was written and the staging directory and closes every descriptor. A hard crash can leave a ``.partial-*``
      directory, which every reader ignores. ``rename`` cannot replace a non-empty directory, so a published result can
      never be replaced.
    * ``write_new_file``: the file is written under a hidden temporary name and published with ``link`` (which fails if
      the target exists, so concurrent writers can neither overwrite nor interleave), followed by a sidecar
      ``<name>.MANIFEST.json`` published the same way.

Runtime state and logs (``append_log``, ``replace_state_file``) are NOT results. They follow the same protected-path
and descriptor rules, but a log is append-only (never truncated) and a state file is replaced atomically. They are used
only by the simulated operator console's message logs and call registry. ``append_log`` refuses an existing target with
more than one hard link (a hard link could alias a file inside a protected root); ``replace_state_file`` renames over the
link itself, so the linked original is never modified. ``write_new_file`` rolls back its published file if the sidecar
manifest cannot be published (Stage 5D).

Randomness for names comes from ``secrets`` (OS entropy), never from numpy or the simulation's streams.
"""

from __future__ import annotations

import contextlib
import errno
import hashlib
import json
import os
import secrets
import stat
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
PROTECTED_MANIFEST = "protected_paths.txt"
# Minimum protected set; cannot be weakened by editing or deleting protected_paths.txt.
BUILTIN_PROTECTED = ("docs", "submission", "scenarios", "src", "tests", "README.md", "RUNNING.md", "CLAUDE.md",
                     "pyproject.toml", "constraints.txt", "requirements.txt", "requirements-dev.txt", "Makefile",
                     "Dockerfile", ".git", PROTECTED_MANIFEST)
DEFAULT_RUNS_ROOT = REPO_ROOT / "runs"
STAGING_PREFIX = ".partial-"
MANIFEST_NAME = "MANIFEST.json"
_O_DIR = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)


class ProtectedPathError(PermissionError):
    """Raised when a write would touch a protected or published path."""


class OutputExistsError(FileExistsError):
    """Raised when a write would reuse an existing file or directory."""


# ------------------------------------------------------------------------------------------------ protected roots

def protected_roots(repo_root: Path = REPO_ROOT) -> list[Path]:
    rels = list(BUILTIN_PROTECTED)
    manifest = repo_root / PROTECTED_MANIFEST
    if manifest.exists():
        for line in manifest.read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if line:
                rels.append(line)
    roots = []
    for r in dict.fromkeys(rels):
        if ".." in Path(r).parts or Path(r).is_absolute():
            continue  # a malformed manifest entry can only ever add protection, never remove it
        roots.append(Path(os.path.realpath(repo_root / r)))
    return roots


def _protected_ids(repo_root: Path) -> dict[tuple[int, int], Path]:
    """Filesystem identity (st_dev, st_ino) of every EXISTING protected root."""
    ids: dict[tuple[int, int], Path] = {}
    for root in protected_roots(repo_root):
        try:
            st = os.stat(root)
        except OSError:
            continue
        ids[(st.st_dev, st.st_ino)] = root
    return ids


def _fold(p: Path | str) -> str:
    return os.path.normcase(os.fspath(p)).casefold()


# ------------------------------------------------------------------------------------------------ checkout boundary

class RepositoryIdentityError(ProtectedPathError):
    """The checkout boundary cannot be established, so EVERY write is refused (fail closed; Stage 5J, N-02)."""


@dataclass(frozen=True)
class CheckoutBoundary:
    """The checkout this code belongs to (``own``) and everything of the same repository that is NOT this checkout
    (``foreign``): every other working tree (the main checkout and each linked worktree) and the git directory."""

    own: Path
    foreign: tuple[Path, ...]


def _read_pointer(path: Path, prefix: str | None, base: Path) -> Path:
    """Read a git pointer file (``.git`` file, ``commondir``, ``worktrees/<id>/gitdir``); relative values resolve
    against ``base``. Anything unreadable or malformed raises RepositoryIdentityError."""
    try:
        text = path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError) as e:
        raise RepositoryIdentityError(f"cannot read git pointer {path}: {e}") from e
    if prefix is not None:
        if not text.startswith(prefix):
            raise RepositoryIdentityError(f"malformed git pointer {path}: expected '{prefix} <path>'")
        text = text[len(prefix):].strip()
    if not text or "\n" in text or "\0" in text:
        raise RepositoryIdentityError(f"malformed git pointer {path}")
    p = Path(text)
    return Path(os.path.realpath(p if p.is_absolute() else base / p))


def checkout_boundary(repo_root: Path = REPO_ROOT) -> CheckoutBoundary:
    """Discover every checkout of the repository that ``repo_root`` belongs to, from git's own metadata (no ``git``
    process, no assumed paths; relative worktree pointers supported).

    * no ``.git`` at ``repo_root`` (an installed copy, a container image): the tree itself is the whole boundary;
    * ``.git`` directory: this is the main working tree; linked worktrees are read from ``.git/worktrees/*/gitdir``;
    * ``.git`` file: this is a linked worktree; its ``gitdir`` and ``commondir`` lead to the shared git directory, whose
      parent (if it is a ``.git`` directory) is the main working tree, and whose ``worktrees/*/gitdir`` list the others.
    Any ``.git`` that exists but cannot be resolved raises RepositoryIdentityError (fail closed). A stale worktree
    entry whose directory is gone is still listed, so a write can never recreate it."""
    own = Path(os.path.realpath(repo_root))
    dotgit = own / ".git"
    if not os.path.lexists(dotgit):
        return CheckoutBoundary(own, ())
    if os.path.isdir(dotgit):
        common = Path(os.path.realpath(dotgit))
    elif os.path.isfile(dotgit):
        gitdir = _read_pointer(dotgit, "gitdir:", own)
        if not gitdir.is_dir():
            raise RepositoryIdentityError(f"{dotgit} points to a missing git directory {gitdir}")
        cd = gitdir / "commondir"
        common = _read_pointer(cd, None, gitdir) if os.path.lexists(cd) else gitdir
        if not common.is_dir():
            raise RepositoryIdentityError(f"{cd} points to a missing git directory {common}")
    else:
        raise RepositoryIdentityError(f"{dotgit} is neither a directory nor a gitdir file")
    trees: set[Path] = set()
    if common.name == ".git":
        trees.add(common.parent)        # the main working tree (absent for a bare repository)
    wt = common / "worktrees"
    if os.path.lexists(wt):
        try:
            entries = sorted(os.listdir(wt))
        except OSError as e:
            raise RepositoryIdentityError(f"cannot list linked worktrees in {wt}: {e}") from e
        for entry in entries:
            admin = wt / entry
            if os.path.isdir(admin):
                p = _read_pointer(admin / "gitdir", None, admin)
                trees.add(p.parent if p.name == ".git" else p)
    own_id = os.stat(own)
    foreign = set()
    for t in trees:
        with contextlib.suppress(OSError):
            st = os.stat(t)
            if (st.st_dev, st.st_ino) == (own_id.st_dev, own_id.st_ino):
                continue                # this checkout, spelled differently
        if t != own:
            foreign.add(t)
    foreign.add(common)                 # the repository database is never a result location
    return CheckoutBoundary(own, tuple(sorted(foreign)))


def _foreign_string_hit(real: Path, b: CheckoutBoundary) -> Path | None:
    """By case-folded real path: the DEEPEST checkout root containing ``real`` owns it (a worktree nested inside the
    main checkout owns its own subtree). Returns that root if it is foreign."""
    r = _fold(real)
    best: tuple[int, Path, bool] | None = None
    for root, mine in ((b.own, True), *((f, False) for f in b.foreign)):
        rr = _fold(root)
        if (r == rr or r.startswith(rr.rstrip(os.sep) + os.sep)) and (best is None or len(rr) > best[0]):
            best = (len(rr), root, mine)
    return best[1] if best is not None and not best[2] else None


def _boundary_ids(b: CheckoutBoundary) -> tuple[tuple[int, int], dict[tuple[int, int], Path]]:
    st = os.stat(b.own)
    foreign: dict[tuple[int, int], Path] = {}
    for f in b.foreign:
        with contextlib.suppress(OSError):
            fs = os.stat(f)
            foreign[(fs.st_dev, fs.st_ino)] = f
    return (st.st_dev, st.st_ino), foreign


def _string_hit(real: Path, roots: list[Path]) -> Path | None:
    r = _fold(real)
    for root in roots:
        rr = _fold(root)
        if r == rr or r.startswith(rr.rstrip(os.sep) + os.sep):
            return root
    return None


def _real(path: Path) -> Path:
    return Path(os.path.realpath(os.path.abspath(path)))


def _refuse_dotdot(path: Path | str) -> None:
    if ".." in Path(path).parts:
        raise ProtectedPathError(f"refusing path with '..' segments: {path}")


def check_not_protected(path: Path, repo_root: Path = REPO_ROOT) -> Path:
    """Refuse raw '..' segments and any path that is, or lies inside, a protected root (by case-folded real path AND by
    the filesystem identity of the path and of every existing ancestor). Returns the resolved real path."""
    _refuse_dotdot(path)
    boundary = checkout_boundary(repo_root)   # raises (fail closed) if the boundary cannot be established
    real = _real(Path(path))
    hit = _string_hit(real, protected_roots(repo_root))
    if hit is not None:
        raise ProtectedPathError(f"refusing to write inside protected path {hit}: {path}")
    other = _foreign_string_hit(real, boundary)
    if other is not None:
        raise ProtectedPathError(f"refusing to write inside another checkout of this repository ({other}): {path}")
    ids = _protected_ids(repo_root)
    own_id, foreign_ids = _boundary_ids(boundary)
    owned = False
    cur = real
    while True:
        try:
            st = os.stat(cur)
        except OSError:
            st = None
        if st is not None:
            key = (st.st_dev, st.st_ino)
            if key in ids:
                raise ProtectedPathError(f"refusing to write inside protected path {ids[key]} "
                                         f"(same filesystem object as {cur}): {path}")
            if not owned and key == own_id:
                owned = True    # inside this checkout: an enclosing checkout (nested worktree) does not own it
            elif not owned and key in foreign_ids:
                raise ProtectedPathError(f"refusing to write inside another checkout of this repository "
                                         f"({foreign_ids[key]}; same filesystem object as {cur}): {path}")
        if cur.parent == cur:
            return real
        cur = cur.parent


def _fd_realpath(fd: int) -> Path | None:
    """Real path of an open directory descriptor (macOS F_GETPATH, Linux /proc), or None if unavailable."""
    try:
        if sys.platform == "darwin":
            import fcntl

            raw = fcntl.fcntl(fd, getattr(fcntl, "F_GETPATH", 50), b"\0" * 1024)
            return Path(raw.split(b"\0", 1)[0].decode())
        if sys.platform.startswith("linux"):
            return Path(os.readlink(f"/proc/self/fd/{fd}"))
    except OSError:
        return None
    return None


def check_fd_not_protected(fd: int, repo_root: Path = REPO_ROOT) -> None:
    """Verify that an open directory descriptor neither is nor lies inside a protected root.

    Walks ``..`` from the descriptor itself up to ``/`` and compares (st_dev, st_ino) with the protected roots, so no
    path string (case variant, renamed component) can mislead it. Also checks the kernel-reported path
    case-insensitively."""
    boundary = checkout_boundary(repo_root)
    ids = _protected_ids(repo_root)
    own_id, foreign_ids = _boundary_ids(boundary)
    owned = False
    cur = os.dup(fd)
    try:
        seen: set[tuple[int, int]] = set()
        while True:
            st = os.fstat(cur)
            key = (st.st_dev, st.st_ino)
            if key in ids:
                raise ProtectedPathError(f"open directory is or lies inside protected path {ids[key]}")
            if not owned and key == own_id:
                owned = True
            elif not owned and key in foreign_ids:
                raise ProtectedPathError(f"open directory lies inside another checkout of this repository "
                                         f"({foreign_ids[key]})")
            if key in seen:  # '..' of '/' is '/'
                break
            seen.add(key)
            try:
                nxt = os.open("..", _O_DIR, dir_fd=cur)
            except PermissionError:
                break  # an unreadable ancestor: the kernel-path check below still applies
            os.close(cur)
            cur = nxt
    finally:
        os.close(cur)
    real = _fd_realpath(fd)
    if real is not None:
        resolved = Path(os.path.realpath(real))
        hit = _string_hit(resolved, protected_roots(repo_root))
        if hit is not None:
            raise ProtectedPathError(f"open directory resolves inside protected path {hit}")
        other = _foreign_string_hit(resolved, boundary)
        if other is not None:
            raise ProtectedPathError(f"open directory resolves inside another checkout of this repository ({other})")


def _plain_name(name: str) -> str:
    if not name or "/" in name or "\\" in name or name in (".", "..") or "\0" in name:
        raise ValueError(f"file name must be a plain name, got {name!r}")
    return name


def _exists_at(name: str, dir_fd: int) -> bool:
    try:
        os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
    except FileNotFoundError:
        return False
    return True


def open_verified_dir(path: Path, repo_root: Path = REPO_ROOT, create: bool = True) -> int:
    """Open a directory (creating missing components if ``create``) that is verified neither to be nor to lie inside a
    protected root. Returns a directory descriptor; the caller must close it.

    Nothing is created until the deepest existing ancestor has been opened and verified. Each missing component is
    created relative to the verified parent descriptor and opened with O_NOFOLLOW, so a refused request creates nothing
    and a racing symlink swap cannot redirect the creation."""
    _refuse_dotdot(path)
    p = Path(os.path.abspath(path))
    check_not_protected(p, repo_root)
    missing: list[str] = []
    cur = p
    while not os.path.lexists(cur):
        missing.append(_plain_name(cur.name))
        cur = cur.parent
    if missing and not create:
        raise FileNotFoundError(f"directory does not exist: {path}")
    fd = os.open(cur, _O_DIR)
    try:
        check_fd_not_protected(fd, repo_root)
        for name in reversed(missing):
            with contextlib.suppress(FileExistsError):  # created concurrently: opened O_NOFOLLOW and verified below
                os.mkdir(name, 0o755, dir_fd=fd)
            nfd = os.open(name, _O_DIR | _O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = nfd
            check_fd_not_protected(fd, repo_root)
        return fd
    except BaseException:
        os.close(fd)
        raise


# ------------------------------------------------------------------------------------------------ primitives

def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        n = os.write(fd, view)
        view = view[n:]
    os.fsync(fd)


def _fsync_dir(fd: int) -> None:
    with contextlib.suppress(OSError):  # some filesystems do not support fsync on directories
        os.fsync(fd)


def utc_stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def unique_name() -> str:
    return f"{utc_stamp()}-{secrets.token_hex(4)}"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ------------------------------------------------------------------------------------------------ SafeDir

class SafeDir:
    """A NEW output directory, published atomically.

    Use it as a context manager. On a clean exit the directory is completed (``MANIFEST.json`` is written if the
    caller did not write it) and published with one ``rename``. On an exception every file written is removed, the
    staging directory is removed and every descriptor is closed. ``path`` is the FINAL location, which exists only after
    publication; ``staging_path`` is where files live until then."""

    def __init__(self, path: Path, repo_root: Path = REPO_ROOT) -> None:
        _refuse_dotdot(path)
        self.repo_root = repo_root
        self.path = Path(os.path.abspath(path))
        self.name = _plain_name(self.path.name)
        self.written: dict[str, dict[str, Any]] = {}
        self.staging_name = ""
        self._fd = -1
        self._parent_fd = -1
        self._manifest = False
        self._state = "init"
        check_not_protected(self.path, repo_root)
        self._parent_fd = open_verified_dir(self.path.parent, repo_root, create=True)
        try:
            if _exists_at(self.name, self._parent_fd):
                raise OutputExistsError(f"output directory already exists (no overwrite): {self.path}")
            self.staging_name = f"{STAGING_PREFIX}{self.name}-{secrets.token_hex(4)}"
            os.mkdir(self.staging_name, 0o755, dir_fd=self._parent_fd)
            self._fd = os.open(self.staging_name, _O_DIR | _O_NOFOLLOW, dir_fd=self._parent_fd)
            check_fd_not_protected(self._fd, repo_root)
        except BaseException:
            self._cleanup()
            self._state = "aborted"
            raise
        self.staging_path = self.path.parent / self.staging_name
        self._state = "open"

    # -- writing
    def write_bytes(self, name: str, data: bytes) -> Path:
        if self._state != "open":
            raise RuntimeError(f"SafeDir is {self._state}; cannot write {name}")
        _plain_name(name)
        if name == MANIFEST_NAME and self._manifest:
            raise OutputExistsError(f"manifest already written: {self.path / name}")
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_NOFOLLOW
        try:
            fd = os.open(name, flags, 0o644, dir_fd=self._fd)
        except FileExistsError as e:
            raise OutputExistsError(f"file already exists (no overwrite): {self.path / name}") from e
        self.written[name] = {"bytes": len(data), "sha256": _sha(data)}  # recorded first so a failure cleans it up
        try:
            _write_all(fd, data)
        finally:
            os.close(fd)
        return self.path / name

    def write_text(self, name: str, text: str) -> Path:
        return self.write_bytes(name, text.encode("utf-8"))

    def write_manifest(self, extra: dict[str, Any] | None = None) -> Path:
        files = {k: v for k, v in sorted(self.written.items()) if k != MANIFEST_NAME}
        body = {"directory": str(self.path), "created_utc": utc_stamp(), "complete": True, "files": files,
                **(extra or {})}
        out = self.write_text(MANIFEST_NAME, json.dumps(body, indent=1, sort_keys=True, default=str))
        self._manifest = True
        return out

    # -- completion
    def publish(self) -> Path:
        if self._state != "open":
            raise RuntimeError(f"SafeDir is {self._state}")
        try:
            if not self._manifest:
                self.write_manifest()
            _fsync_dir(self._fd)
            os.close(self._fd)
            self._fd = -1
            if _exists_at(self.name, self._parent_fd):
                raise OutputExistsError(f"output directory appeared while writing (no overwrite): {self.path}")
            try:
                # POSIX rename cannot replace a non-empty directory, nor a non-directory with a directory, so a
                # published result can never be replaced. (An EMPTY directory created by someone else in the instant
                # between the check above and this call would be replaced; it holds no data.)
                os.rename(self.staging_name, self.name, src_dir_fd=self._parent_fd, dst_dir_fd=self._parent_fd)
            except OSError as e:
                if e.errno in (errno.EEXIST, errno.ENOTEMPTY, errno.ENOTDIR, errno.EISDIR):
                    raise OutputExistsError(f"output directory exists (no overwrite): {self.path}") from e
                raise
            _fsync_dir(self._parent_fd)
        except BaseException:
            self.abort()
            raise
        self._state = "published"
        os.close(self._parent_fd)
        self._parent_fd = -1
        return self.path

    def abort(self) -> None:
        """Remove everything this SafeDir wrote and its staging directory; close every descriptor."""
        if self._state in ("published", "aborted"):
            return
        self._cleanup()
        self._state = "aborted"

    def _cleanup(self) -> None:
        dfd = self._fd
        if dfd < 0 and self._parent_fd >= 0 and self.staging_name:
            try:
                dfd = os.open(self.staging_name, _O_DIR | _O_NOFOLLOW, dir_fd=self._parent_fd)
            except OSError:
                dfd = -1
        if dfd >= 0:
            for n in [*self.written, MANIFEST_NAME]:
                with contextlib.suppress(OSError):
                    os.unlink(n, dir_fd=dfd)
            os.close(dfd)
        self._fd = -1
        if self._parent_fd >= 0:
            if self.staging_name:
                # If something we did not write appeared in it, rmdir fails: it is left hidden and never selected.
                with contextlib.suppress(OSError):
                    os.rmdir(self.staging_name, dir_fd=self._parent_fd)
            os.close(self._parent_fd)
            self._parent_fd = -1

    def close(self) -> None:
        if self._state == "open":
            self.publish()

    def __enter__(self) -> SafeDir:
        return self

    def __exit__(self, exc_type: object, *exc: object) -> None:
        if exc_type is None:
            self.close()
        else:
            self.abort()

    def __del__(self) -> None:  # never leak descriptors if a caller forgot to close
        if getattr(self, "_state", None) == "open":
            with contextlib.suppress(Exception):
                self.abort()


def new_output_dir(kind: str, root: Path | None = None, repo_root: Path = REPO_ROOT) -> SafeDir:
    """A fresh directory ``<root>/<kind>/<UTC>-<hex>/`` (default root: runs/), published on close."""
    if not kind or "/" in kind or "\\" in kind or "\0" in kind or ".." in kind or kind == ".":
        raise ValueError(f"invalid output kind {kind!r}")   # '.' would silently write into the root itself (5J)
    base = Path(root) if root is not None else DEFAULT_RUNS_ROOT
    return SafeDir(base / kind / unique_name(), repo_root)


# ------------------------------------------------------------------------------------------------ single files

def _publish_file(dfd: int, name: str, data: bytes) -> tuple[int, int]:
    """Write ``data`` to a hidden temporary file and publish it as ``name`` with link(), which fails if it exists.
    Returns the (st_dev, st_ino) identity of the published file."""
    tmp = f"{STAGING_PREFIX}{name}-{secrets.token_hex(4)}"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_NOFOLLOW, 0o644, dir_fd=dfd)
    try:
        try:
            _write_all(fd, data)
            st = os.fstat(fd)
        finally:
            os.close(fd)
        try:
            os.link(tmp, name, src_dir_fd=dfd, dst_dir_fd=dfd, follow_symlinks=False)
        except FileExistsError as e:
            raise OutputExistsError(f"file already exists (no overwrite): {name}") from e
        return st.st_dev, st.st_ino
    finally:
        with contextlib.suppress(OSError):
            os.unlink(tmp, dir_fd=dfd)


def write_new_file(path: Path, data: str | bytes, repo_root: Path = REPO_ROOT,
                   manifest: dict[str, Any] | bool = True) -> Path:
    """Write one file at a chosen path that must not exist yet and must not be protected.

    Publication is atomic and exclusive (``link``): readers never see a partial file, and concurrent writers can
    neither overwrite each other nor interleave. Unless ``manifest`` is False, a sidecar ``<name>.MANIFEST.json``
    records its SHA-256 (a dict adds fields to it)."""
    _refuse_dotdot(path)
    path = Path(os.path.abspath(path))
    name = _plain_name(path.name)
    check_not_protected(path, repo_root)
    raw = data.encode("utf-8") if isinstance(data, str) else data
    side = f"{name}.MANIFEST.json"
    dfd = open_verified_dir(path.parent, repo_root, create=True)
    try:
        if _exists_at(name, dfd) or (manifest is not False and _exists_at(side, dfd)):
            raise OutputExistsError(f"file already exists (no overwrite): {path}")
        ident = _publish_file(dfd, name, raw)
        if manifest is not False:
            body = {"file": name, "directory": str(path.parent), "created_utc": utc_stamp(), "complete": True,
                    "bytes": len(raw), "sha256": _sha(raw), **(manifest if isinstance(manifest, dict) else {})}
            try:
                _publish_file(dfd, side, json.dumps(body, indent=1, sort_keys=True, default=str).encode("utf-8"))
            except BaseException:
                # Roll back: never leave a published result without its manifest. Only the file THIS call published
                # is removed (identity checked); an exclusive link means nobody else can have replaced it.
                with contextlib.suppress(OSError):
                    st = os.stat(name, dir_fd=dfd, follow_symlinks=False)
                    if (st.st_dev, st.st_ino) == ident:
                        os.unlink(name, dir_fd=dfd)
                raise
        _fsync_dir(dfd)
    finally:
        os.close(dfd)
    return path


# ------------------------------------------------------------------------------------------------ runtime state / logs

def _check_regular(fd: int, repo_root: Path) -> None:
    """An existing log may be appended to only if it is a regular file with exactly ONE link. A hard link (link count
    > 1) could make a harmless-looking path an alias of a file inside a protected root, which the path and
    ancestor-identity checks cannot see, so it is refused (Stage 5D)."""
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode):
        raise ProtectedPathError("target is not a regular file")
    if st.st_nlink != 1:
        raise ProtectedPathError(f"target has {st.st_nlink} hard links; refusing to append through a possible alias")
    if (st.st_dev, st.st_ino) in _protected_ids(repo_root):
        raise ProtectedPathError("target is a protected file")


def append_log(path: Path, text: str, repo_root: Path = REPO_ROOT) -> Path:
    """Append to a runtime log. Never truncates; refuses protected paths, symlinks and non-regular files."""
    _refuse_dotdot(path)
    path = Path(os.path.abspath(path))
    name = _plain_name(path.name)
    check_not_protected(path, repo_root)
    dfd = open_verified_dir(path.parent, repo_root, create=True)
    try:
        fd = os.open(name, os.O_WRONLY | os.O_APPEND | os.O_CREAT | _O_NOFOLLOW, 0o644, dir_fd=dfd)
        try:
            _check_regular(fd, repo_root)
            _write_all(fd, text.encode("utf-8"))
        finally:
            os.close(fd)
    finally:
        os.close(dfd)
    return path


def replace_state_file(path: Path, text: str, repo_root: Path = REPO_ROOT) -> Path:
    """Atomically replace a runtime STATE file (never a result): written to a hidden temporary file, then renamed over
    the old state. Refuses protected paths; a symlink at the target is replaced, never followed."""
    _refuse_dotdot(path)
    path = Path(os.path.abspath(path))
    name = _plain_name(path.name)
    check_not_protected(path, repo_root)
    dfd = open_verified_dir(path.parent, repo_root, create=True)
    try:
        tmp = f"{STAGING_PREFIX}{name}-{secrets.token_hex(4)}"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_NOFOLLOW, 0o600, dir_fd=dfd)
        try:
            _write_all(fd, text.encode("utf-8"))
        finally:
            os.close(fd)
        try:
            os.rename(tmp, name, src_dir_fd=dfd, dst_dir_fd=dfd)
        except BaseException:
            os.unlink(tmp, dir_fd=dfd)
            raise
        _fsync_dir(dfd)
    finally:
        os.close(dfd)
    return path


# ------------------------------------------------------------------------------------------------ readers

def verify_manifest(directory: Path, required: tuple[str, ...] = (), require_complete: bool = True) -> tuple[bool, str]:
    """True if ``directory`` holds a ``MANIFEST.json`` whose recorded SHA-256 matches every listed file and which lists
    every ``required`` file. With ``require_complete`` (the default, used for result selection) it must also carry the
    Stage 5B ``"complete": true`` marker; manifests written before Stage 5B lack it and can be hash-verified with
    ``require_complete=False``. Read-only."""
    try:
        body = json.loads((Path(directory) / MANIFEST_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return False, f"manifest missing or unreadable: {type(e).__name__}"
    if require_complete and body.get("complete") is not True:
        return False, "manifest not marked complete"
    files = body.get("files")
    if not isinstance(files, dict) or not files:
        return False, "manifest lists no files"
    for name in required:
        if name not in files:
            return False, f"manifest does not list {name}"
    for name, meta in files.items():
        try:
            data = (Path(directory) / name).read_bytes()
        except OSError:
            return False, f"listed file missing: {name}"
        if not isinstance(meta, dict) or _sha(data) != meta.get("sha256"):
            return False, f"hash mismatch: {name}"
    return True, "ok"


def read_manifest(directory: Path) -> dict[str, Any]:
    body: dict[str, Any] = json.loads((Path(directory) / MANIFEST_NAME).read_text(encoding="utf-8"))
    return body
