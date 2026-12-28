"""Stage 5J, N-02: an operation launched from one checkout of the repository cannot write into another checkout.

Every test builds REAL git repositories with real ``git worktree`` checkouts in a temporary directory (no user-specific
paths), then drives the public writers of ``safe_io`` with ``repo_root`` set to one checkout. A refused write must raise
``ProtectedPathError`` AND leave every other checkout byte-for-byte unchanged (nothing created, nothing modified)."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from urjasetu.lab import safe_io as sio

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is required to build real worktrees")

GIT = ("git", "-c", "user.name=urjasetu-test", "-c", "user.email=test@example.invalid", "-c", "init.defaultBranch=main",
       "-c", "core.autocrlf=false")


def git(cwd: Path, *args: str) -> str:
    env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}
    return subprocess.run([*GIT, *args], cwd=cwd, check=True, capture_output=True, text=True, env=env).stdout


def snapshot(root: Path) -> dict[str, tuple[str, str]]:
    """Every entry under ``root`` (including .git) with its type and content hash; symlinks are not followed."""
    out: dict[str, tuple[str, str]] = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for name in dirnames + filenames:
            p = Path(dirpath) / name
            rel = str(p.relative_to(root))
            if p.is_symlink():
                out[rel] = ("link", os.readlink(p))
            elif p.is_dir():
                out[rel] = ("dir", "")
            else:
                out[rel] = ("file", hashlib.sha256(p.read_bytes()).hexdigest())
    return out


@pytest.fixture()
def repo(tmp_path: Path) -> dict[str, Path]:
    """main (a normal checkout with published results and a protected archive), two sibling worktrees, one worktree
    nested inside the main checkout, and a directory outside every checkout."""
    main = tmp_path / "main"
    main.mkdir()
    git(main, "init", "-q")
    (main / "docs" / "results").mkdir(parents=True)
    (main / "docs" / "results" / "benchmark.json").write_text('{"published": true}\n')
    (main / "evidence" / "series" / "archive-1").mkdir(parents=True)
    (main / "evidence" / "series" / "archive-1" / "MANIFEST.json").write_text("{}\n")
    (main / "protected_paths.txt").write_text("docs/results\nevidence/series/archive-1\n")
    (main / ".gitignore").write_text("runs/\nout/\n.claude/\n")
    git(main, "add", "-A")
    git(main, "commit", "-q", "-m", "fixture")
    (main / "runs").mkdir()
    git(main, "worktree", "add", "-q", str(tmp_path / "wt1"), "-b", "f1")
    git(main, "worktree", "add", "-q", str(tmp_path / "wt2"), "-b", "f2")
    git(main, "worktree", "add", "-q", str(main / ".claude" / "worktrees" / "nested"), "-b", "f3")
    for w in ("wt1", "wt2"):
        (tmp_path / w / "runs").mkdir()
    (main / ".claude" / "worktrees" / "nested" / "runs").mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    return {"main": Path(os.path.realpath(main)), "wt1": Path(os.path.realpath(tmp_path / "wt1")),
            "wt2": Path(os.path.realpath(tmp_path / "wt2")),
            "nested": Path(os.path.realpath(main / ".claude" / "worktrees" / "nested")),
            "outside": Path(os.path.realpath(outside)), "tmp": Path(os.path.realpath(tmp_path))}


# The public writers, each pointed at a target path.
WRITERS: dict[str, Callable[[Path, Path], Any]] = {
    "write_new_file": lambda target, rr: sio.write_new_file(target / "result.json", "{}", repo_root=rr),
    "SafeDir": lambda target, rr: sio.SafeDir(target / "run-dir", repo_root=rr).publish(),
    "new_output_dir": lambda target, rr: sio.new_output_dir("kind", root=target, repo_root=rr).publish(),
    "append_log": lambda target, rr: sio.append_log(target / "log.jsonl", "x\n", repo_root=rr),
    "replace_state_file": lambda target, rr: sio.replace_state_file(target / "state.json", "{}", repo_root=rr),
}


def refused(fn: Callable[[], Any], *untouched: Path) -> None:
    before = {p: snapshot(p) for p in untouched}
    with pytest.raises(sio.ProtectedPathError):
        fn()
    for p in untouched:
        assert snapshot(p) == before[p], f"a refused write changed {p}"


# ------------------------------------------------------------------------------------------------ discovery


def _git_worktrees(cwd: Path) -> set[Path]:
    out = git(cwd, "worktree", "list", "--porcelain")
    return {Path(os.path.realpath(line[len("worktree "):])) for line in out.splitlines() if line.startswith("worktree ")}


@pytest.mark.parametrize("who", ["main", "wt1", "wt2", "nested"])
def test_boundary_matches_git_worktree_list(repo: dict[str, Path], who: str) -> None:
    b = sio.checkout_boundary(repo[who])
    assert b.own == repo[who]
    trees = _git_worktrees(repo[who])
    assert set(b.foreign) - {repo["main"] / ".git"} == trees - {repo[who]}
    assert repo["main"] / ".git" in b.foreign


def test_the_real_repository_boundary_matches_git() -> None:
    """The checkout this test suite runs in (whatever its layout: main checkout, worktree, CI clone)."""
    root = sio.REPO_ROOT
    b = sio.checkout_boundary(root)
    assert b.own == Path(os.path.realpath(root))
    if not (root / ".git").exists():
        assert b.foreign == ()
        return
    common = Path(os.path.realpath(root / git(root, "rev-parse", "--git-common-dir").strip()))
    assert set(b.foreign) == (_git_worktrees(root) - {b.own}) | {common}


# ------------------------------------------------------------------------------------------------ main vs worktree


@pytest.mark.parametrize("writer", sorted(WRITERS))
@pytest.mark.parametrize("sub", ["docs/results", "runs", "out", "evidence/series", "brand/new/dir"])
def test_a_worktree_cannot_write_into_the_main_checkout(repo: dict[str, Path], writer: str, sub: str) -> None:
    """The N-02 case: from a feature worktree, nothing can be created anywhere in the main checkout, protected or not
    (its docs/results/ above all), and no directory on the way is created."""
    refused(lambda: WRITERS[writer](repo["main"] / sub, repo["wt1"]), repo["main"])


@pytest.mark.parametrize("writer", sorted(WRITERS))
def test_the_main_checkout_cannot_write_into_a_worktree(repo: dict[str, Path], writer: str) -> None:
    for w in ("wt1", "wt2", "nested"):
        refused(lambda w=w: WRITERS[writer](repo[w] / "runs", repo["main"]), repo[w])


def test_independent_worktrees_cannot_write_into_each_other(repo: dict[str, Path]) -> None:
    for src, dst in (("wt1", "wt2"), ("wt2", "wt1"), ("wt1", "nested"), ("nested", "wt2")):
        for writer in WRITERS.values():
            refused(lambda writer=writer, src=src, dst=dst: writer(repo[dst] / "runs", repo[src]), repo[dst])


@pytest.mark.parametrize("who", ["main", "wt1", "nested"])
def test_legitimate_outputs_still_work(repo: dict[str, Path], who: str) -> None:
    """Each checkout can still write its own outputs and anything outside every checkout."""
    rr = repo[who]
    for target in (rr / "runs", repo["outside"] / who):
        for name, writer in WRITERS.items():
            writer(target / name, rr)
    assert (rr / "runs" / "write_new_file" / "result.json").is_file()
    assert (repo["outside"] / who / "append_log" / "log.jsonl").is_file()


def test_a_nested_worktree_owns_its_subtree_but_not_the_enclosing_checkout(repo: dict[str, Path]) -> None:
    nested, main = repo["nested"], repo["main"]
    sio.write_new_file(nested / "runs" / "ok.json", "{}", repo_root=nested)
    refused(lambda: sio.write_new_file(main / "runs" / "x.json", "{}", repo_root=nested), main / "runs")
    refused(lambda: sio.write_new_file(main / ".claude" / "x.json", "{}", repo_root=nested), main / ".claude" / "worktrees")


def test_the_git_directory_is_never_a_result_location(repo: dict[str, Path]) -> None:
    for who in ("main", "wt1"):
        refused(lambda who=who: sio.write_new_file(repo["main"] / ".git" / "hooks" / "x", "x", repo_root=repo[who]),
                repo["main"] / ".git")
        refused(lambda who=who: sio.new_output_dir("k", root=repo["main"] / ".git" / "worktrees", repo_root=repo[who]),
                repo["main"] / ".git")


# ------------------------------------------------------------------------------------------------ path spellings


def test_relative_paths_are_resolved_against_the_working_directory(repo: dict[str, Path],
                                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    """A worktree's code run with the current directory in the main checkout: 'runs/x' means the MAIN checkout's runs."""
    monkeypatch.chdir(repo["main"])
    refused(lambda: sio.write_new_file(Path("runs/x.json"), "{}", repo_root=repo["wt1"]), repo["main"])
    refused(lambda: sio.new_output_dir("kind", root=Path("runs"), repo_root=repo["wt1"]).publish(), repo["main"])
    monkeypatch.chdir(repo["wt1"])
    assert sio.write_new_file(Path("runs/x.json"), "{}", repo_root=repo["wt1"]) == repo["wt1"] / "runs" / "x.json"


def test_parent_directory_traversal_is_refused(repo: dict[str, Path]) -> None:
    wt1, main = repo["wt1"], repo["main"]
    escape = wt1 / "runs" / ".." / ".." / main.name / "docs" / "results"
    for writer in WRITERS.values():
        refused(lambda writer=writer: writer(escape, wt1), main)
    refused(lambda: sio.write_new_file(Path(f"{wt1}/runs/../runs/x.json"), "{}", repo_root=wt1), wt1 / "runs")


def test_case_variants_of_another_checkout_are_refused(repo: dict[str, Path]) -> None:
    """On a case-insensitive filesystem 'MAIN' IS the main checkout; on a case-sensitive one refusing it is the safe
    direction (the case-folded comparison over-refuses, it never under-refuses)."""
    variant = repo["main"].parent / repo["main"].name.upper() / "runs"
    refused(lambda: sio.write_new_file(variant / "x.json", "{}", repo_root=repo["wt1"]), repo["main"])


@pytest.mark.parametrize("link_at, link_to", [
    ("runs/to_docs", "main/docs"),            # a symlink inside the worktree's own runs/ into the main checkout
    ("escape", "main"),                       # a symlink to the main checkout's root
    ("runs/to_wt2", "wt2/runs"),              # into a sibling worktree
    ("runs/to_git", "main/.git"),             # into the repository database
])
def test_symlink_escapes_are_refused(repo: dict[str, Path], link_at: str, link_to: str) -> None:
    head, _, tail = link_to.partition("/")
    dest = repo[head] / tail if tail else repo[head]
    link = repo["wt1"] / link_at
    link.symlink_to(dest, target_is_directory=True)
    for writer in WRITERS.values():
        refused(lambda writer=writer: writer(link, repo["wt1"]), repo[head])
        refused(lambda writer=writer: writer(link / "deeper" / "dir", repo["wt1"]), repo[head])


def test_a_symlinked_runs_directory_shared_with_another_checkout_is_refused(repo: dict[str, Path]) -> None:
    """Output-directory collision: a worktree whose runs/ is a symlink to the main checkout's runs/ would make two
    checkouts' results collide; the default output root is refused instead."""
    wt2 = repo["wt2"]
    (wt2 / "runs").rmdir()
    (wt2 / "runs").symlink_to(repo["main"] / "runs", target_is_directory=True)
    refused(lambda: sio.new_output_dir("benchmarks", root=wt2 / "runs", repo_root=wt2).publish(), repo["main"])


def test_a_symlink_to_a_location_outside_every_checkout_is_allowed(repo: dict[str, Path]) -> None:
    link = repo["wt1"] / "runs" / "scratch"
    link.symlink_to(repo["outside"], target_is_directory=True)
    sio.write_new_file(link / "ok.json", "{}", repo_root=repo["wt1"])
    assert (repo["outside"] / "ok.json").is_file()


# ------------------------------------------------------------------------------------------------ archives, collisions


def test_protected_archives_in_either_checkout_are_refused(repo: dict[str, Path]) -> None:
    arch = Path("evidence") / "series" / "archive-1"
    refused(lambda: sio.write_new_file(repo["main"] / arch / "extra.json", "{}", repo_root=repo["wt1"]), repo["main"])
    refused(lambda: sio.write_new_file(repo["wt1"] / arch / "extra.json", "{}", repo_root=repo["wt1"]),
            repo["wt1"] / "evidence")
    refused(lambda: sio.write_new_file(repo["wt1"] / "docs" / "results" / "new.json", "{}", repo_root=repo["wt1"]),
            repo["wt1"] / "docs")
    # A new SIBLING archive in the worktree's own tree is a legitimate write.
    with sio.SafeDir(repo["wt1"] / "evidence" / "series" / "archive-2", repo_root=repo["wt1"]) as d:
        d.write_text("NOTES.md", "new archive\n")
    assert (repo["wt1"] / "evidence" / "series" / "archive-2" / "MANIFEST.json").is_file()


def test_output_directory_collisions_never_overwrite(repo: dict[str, Path]) -> None:
    rr = repo["wt1"]
    with sio.SafeDir(rr / "runs" / "fixed", repo_root=rr) as d:
        d.write_text("a.json", "1")
    before = snapshot(rr / "runs")
    with pytest.raises(sio.OutputExistsError):
        sio.SafeDir(rr / "runs" / "fixed", repo_root=rr)
    sio.write_new_file(rr / "runs" / "single.json", "1", repo_root=rr)
    with pytest.raises(sio.OutputExistsError):
        sio.write_new_file(rr / "runs" / "single.json", "2", repo_root=rr)
    assert (rr / "runs" / "single.json").read_text() == "1"
    assert {k: v for k, v in snapshot(rr / "runs").items() if not k.startswith("single.json")} == before
    a = sio.new_output_dir("same-kind", root=rr / "runs", repo_root=rr)
    b = sio.new_output_dir("same-kind", root=rr / "runs", repo_root=rr)
    assert a.path != b.path
    a.publish()
    b.publish()


# ------------------------------------------------------------------------------------------------ malformed input


def test_nonexistent_paths_in_another_checkout_create_nothing(repo: dict[str, Path]) -> None:
    deep = repo["main"] / "not" / "yet" / "there"
    for writer in WRITERS.values():
        refused(lambda writer=writer: writer(deep, repo["wt1"]), repo["main"])
    assert not (repo["main"] / "not").exists()


@pytest.mark.parametrize("bad", ["bad\0name.json", ".", ".."])
def test_malformed_names_are_rejected(repo: dict[str, Path], bad: str) -> None:
    before = snapshot(repo["wt1"])
    # '.' is normalised away by pathlib ('runs/.' is 'runs', which exists): refused as an existing target.
    with pytest.raises((ValueError, sio.ProtectedPathError, sio.OutputExistsError)):
        sio.write_new_file(repo["wt1"] / "runs" / bad, "{}", repo_root=repo["wt1"])
    with pytest.raises(ValueError):
        sio.new_output_dir(bad if bad != "bad\0name.json" else "a/b", root=repo["wt1"] / "runs", repo_root=repo["wt1"])
    assert snapshot(repo["wt1"]) == before


# ------------------------------------------------------------------------------------------------ fail closed


def _break_dotgit_file(repo: dict[str, Path]) -> None:
    (repo["wt1"] / ".git").write_text("this is not a git pointer\n")


def _point_at_missing_gitdir(repo: dict[str, Path]) -> None:
    (repo["wt1"] / ".git").write_text(f"gitdir: {repo['tmp'] / 'gone'}\n")


def _break_commondir(repo: dict[str, Path]) -> None:
    gitdir = Path((repo["wt1"] / ".git").read_text().split(":", 1)[1].strip())
    if not gitdir.is_absolute():
        gitdir = repo["wt1"] / gitdir
    (gitdir / "commondir").write_text("../../../nowhere\n")


def _break_worktree_entry(repo: dict[str, Path]) -> None:
    admin = repo["main"] / ".git" / "worktrees" / "wt2"
    (admin / "gitdir").unlink()
    (admin / "gitdir").mkdir()          # unreadable as a pointer


def _dotgit_is_a_fifo(repo: dict[str, Path]) -> None:
    (repo["wt1"] / ".git").unlink()
    os.mkfifo(repo["wt1"] / ".git")


@pytest.mark.parametrize("breakage", [_break_dotgit_file, _point_at_missing_gitdir, _break_commondir,
                                      _break_worktree_entry, _dotgit_is_a_fifo])
def test_an_unestablished_boundary_refuses_every_write(repo: dict[str, Path], breakage: Callable[..., None]) -> None:
    """Fail closed: if the checkout boundary cannot be established, nothing is written ANYWHERE, not even outside every
    checkout and not even into the checkout's own runs/."""
    if breakage is _dotgit_is_a_fifo and not hasattr(os, "mkfifo"):
        pytest.skip("no FIFOs on this platform")
    breakage(repo)
    with pytest.raises(sio.RepositoryIdentityError):
        sio.checkout_boundary(repo["wt1"])
    for target in (repo["wt1"] / "runs", repo["outside"] / "x"):
        for writer in WRITERS.values():
            refused(lambda writer=writer, target=target: writer(target, repo["wt1"]), repo["wt1"] / "runs",
                    repo["outside"])


def test_a_tree_without_git_metadata_is_its_own_boundary(tmp_path: Path) -> None:
    """An installed copy or a container image (the Docker context excludes .git): the tree itself is the boundary."""
    plain = tmp_path / "plain"
    (plain / "runs").mkdir(parents=True)
    b = sio.checkout_boundary(plain)
    assert b.own == Path(os.path.realpath(plain)) and b.foreign == ()
    sio.write_new_file(plain / "runs" / "ok.json", "{}", repo_root=plain)
    with pytest.raises(sio.ProtectedPathError):
        sio.write_new_file(plain / "docs" / "x.json", "{}", repo_root=plain)


def test_a_stale_worktree_entry_still_cannot_be_recreated(repo: dict[str, Path]) -> None:
    """A worktree directory deleted without 'git worktree prune' stays registered: a write must not recreate it."""
    shutil.rmtree(repo["wt2"])
    assert repo["wt2"] in sio.checkout_boundary(repo["wt1"]).foreign
    refused(lambda: sio.write_new_file(repo["wt2"] / "runs" / "x.json", "{}", repo_root=repo["wt1"]), repo["tmp"] / "main")
    assert not repo["wt2"].exists()


def test_worktrees_of_a_bare_repository_protect_each_other_and_the_repository(repo: dict[str, Path]) -> None:
    bare = repo["tmp"] / "bare.git"
    git(repo["tmp"], "clone", "-q", "--bare", str(repo["main"]), str(bare))
    git(bare, "worktree", "add", "-q", str(repo["tmp"] / "b1"), "-b", "b1")
    git(bare, "worktree", "add", "-q", str(repo["tmp"] / "b2"), "-b", "b2")
    b1, b2, bare = (Path(os.path.realpath(repo["tmp"] / n)) for n in ("b1", "b2", "bare.git"))
    b = sio.checkout_boundary(b1)
    assert set(b.foreign) == {b2, bare}
    refused(lambda: sio.write_new_file(b2 / "x.json", "{}", repo_root=b1), b2)
    refused(lambda: sio.write_new_file(bare / "x", "{}", repo_root=b1), bare)
    sio.write_new_file(b1 / "ok.json", "{}", repo_root=b1)
