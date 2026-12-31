"""The scope gate. Nothing runs on a target that does not pass load_target.

A target is a local folder: targets/<name>/ with target.toml, src/, harness.c
and tests/. An oss target also lists the git blob hash of every file in src/,
taken from the upstream tree of its pinned commit, and src/ must match exactly.
There is no code here, or anywhere in crashproof, that reaches a remote host:
the source must already be on disk.
"""

from __future__ import annotations

import hashlib
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from crashproof.ledger import ROOT

TARGETS = ROOT / "targets"


class ScopeError(Exception):
    """The target is not allowed. The tool refuses to touch it."""


@dataclass(frozen=True)
class Target:
    name: str
    dir: Path
    kind: str
    source: str
    license: str
    commit: str = ""
    security_policy: str = ""
    disclosure_contact: str = ""
    sources: tuple[str, ...] = ()  # the build recipe. Empty means every .c file directly in src/
    include: tuple[str, ...] = ()
    defines: tuple[str, ...] = ()

    @property
    def src(self) -> Path:
        return self.dir / "src"

    @property
    def harness(self) -> Path:
        return self.dir / "harness.c"

    @property
    def tests(self) -> Path:
        return self.dir / "tests"


def blob_hash(data: bytes) -> str:
    """The name git gives a file with these bytes."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def check_pinned(src: Path, blobs: dict[str, str]) -> None:
    """src/ holds exactly the listed files, byte for byte as git stores them."""
    found = {p.relative_to(src).as_posix(): blob_hash(p.read_bytes()) for p in src.rglob("*") if p.is_file()}
    wrong = sorted(k for k in found.keys() | blobs.keys() if found.get(k) != blobs.get(k))
    if wrong:
        raise ScopeError(f"{src.parent.name}: src/ is not the pinned commit, see {', '.join(wrong)}")


def build_recipe(name: str, data: dict[str, list[str]]) -> dict[str, tuple[str, ...]]:
    """Plain names only: paths inside src/ and NAME or NAME=value defines. Nothing can pass a compiler option."""
    recipe = {key: tuple(data.get(key, [])) for key in ("sources", "include", "defines")}
    for path in recipe["sources"] + recipe["include"]:
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./-]*", path) or ".." in path:
            raise ScopeError(f"{name}: {path!r} is not a path inside src/")
    for define in recipe["defines"]:
        if not re.fullmatch(r"[A-Za-z_]\w*(=\w+)?", define):
            raise ScopeError(f"{name}: {define!r} is not a plain define")
    return recipe


def load_target(name: str, root: Path = TARGETS) -> Target:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name):
        raise ScopeError(f"{name!r}: not a target name")
    folder = root / name
    toml = folder / "target.toml"
    if not toml.is_file():
        raise ScopeError(f"{name}: no target.toml, refusing")
    data = tomllib.loads(toml.read_text(encoding="utf-8"))
    kind = data.get("kind")
    if kind not in ("training", "oss"):
        raise ScopeError(f"{name}: kind must be 'training' or 'oss'")
    needed = ["source", "license"]
    if kind == "oss":
        needed += ["commit", "security_policy", "disclosure_contact"]
    missing = [key for key in needed if not str(data.get(key, "")).strip()]
    if missing:
        raise ScopeError(f"{name}: target.toml is missing {', '.join(missing)}")
    if kind == "oss":
        if not re.fullmatch(r"[0-9a-f]{40}", data["commit"]):
            raise ScopeError(f"{name}: commit must be a full 40 character hash, not a branch or tag")
        if not data["security_policy"].startswith("https://"):
            raise ScopeError(f"{name}: security_policy must be an https URL")
    fields = {key: data[key] for key in ["kind", *needed]}
    recipe = build_recipe(name, data.get("build", {}))
    target = Target(
        name=name, dir=folder, sources=recipe["sources"], include=recipe["include"], defines=recipe["defines"], **fields
    )
    if not target.src.is_dir() or not target.harness.is_file() or not any(target.tests.glob("*")):
        raise ScopeError(f"{name}: needs src/, harness.c and at least one file in tests/")
    if kind == "oss":
        check_pinned(target.src, data.get("blobs", {}))
    return target


def all_targets(root: Path = TARGETS) -> list[str]:
    return sorted(p.name for p in root.iterdir() if p.is_dir())
