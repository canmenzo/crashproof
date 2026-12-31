from pathlib import Path

import pytest

from crashproof.scope import ScopeError, all_targets, blob_hash, load_target

OSS = """kind = "oss"
source = "https://example.org/libdemo"
license = "MIT"
commit = "0123456789abcdef0123456789abcdef01234567"
security_policy = "https://example.org/libdemo/security"
disclosure_contact = "security@example.org"
[blobs]
"a.c" = "c1b0730e0133447badcfd47fd144e254807b06e1"
"""


def make(root: Path, name: str, toml: str | None) -> None:
    folder = root / name
    (folder / "src").mkdir(parents=True)
    (folder / "tests").mkdir()
    (folder / "tests" / "01.bin").write_bytes(b"x")
    (folder / "harness.c").write_text("")
    (folder / "src" / "a.c").write_bytes(b"x")
    if toml is not None:
        (folder / "target.toml").write_text(toml)


def test_every_target_passes_the_gate() -> None:
    kinds = [load_target(name).kind for name in all_targets()]
    assert kinds.count("training") >= 24 and kinds.count("oss") >= 6


def test_blob_hash_is_the_one_git_uses() -> None:
    assert blob_hash(b"hello\n") == "ce013625030ba8dba906f756967f9e9ca394464a"


@pytest.mark.parametrize("name,data", [("a.c", b"y"), ("a.c", None), ("b.c", b"x")])
def test_source_that_differs_from_the_pinned_commit_is_refused(tmp_path: Path, name: str, data: bytes | None) -> None:
    make(tmp_path, "demo", OSS)
    path = tmp_path / "demo" / "src" / name
    if data is None:
        path.unlink()
        (tmp_path / "demo" / "src" / "keep.h").write_bytes(b"x")
    else:
        path.write_bytes(data)
    with pytest.raises(ScopeError, match="pinned commit"):
        load_target("demo", tmp_path)


@pytest.mark.parametrize("recipe", ['sources = ["-o"]', 'include = ["../x"]', 'sources = ["/etc/x"]', 'defines = ["A -B"]'])
def test_build_recipe_cannot_pass_options_or_leave_src(tmp_path: Path, recipe: str) -> None:
    make(tmp_path, "demo", OSS + "[build]\n" + recipe + "\n")
    with pytest.raises(ScopeError):
        load_target("demo", tmp_path)


def test_no_target_toml_is_refused(tmp_path: Path) -> None:
    make(tmp_path, "demo", None)
    with pytest.raises(ScopeError, match="no target.toml"):
        load_target("demo", tmp_path)


def test_unknown_kind_is_refused(tmp_path: Path) -> None:
    make(tmp_path, "demo", 'kind = "live"\nsource = "x"\nlicense = "y"\n')
    with pytest.raises(ScopeError, match="kind"):
        load_target("demo", tmp_path)


def test_complete_oss_target_is_allowed(tmp_path: Path) -> None:
    make(tmp_path, "demo", OSS)
    target = load_target("demo", tmp_path)
    assert target.kind == "oss" and target.disclosure_contact == "security@example.org"


@pytest.mark.parametrize("line", ["commit", "security_policy", "disclosure_contact", "license"])
def test_oss_target_with_a_missing_field_is_refused(tmp_path: Path, line: str) -> None:
    make(tmp_path, "demo", "\n".join(row for row in OSS.splitlines() if not row.startswith(line)))
    with pytest.raises(ScopeError, match=line):
        load_target("demo", tmp_path)


def test_oss_commit_must_be_pinned(tmp_path: Path) -> None:
    make(tmp_path, "demo", OSS.replace("0123456789abcdef0123456789abcdef01234567", "main"))
    with pytest.raises(ScopeError, match="40 character"):
        load_target("demo", tmp_path)


@pytest.mark.parametrize("name", ["../demo", "https://example.org", "demo/..", ""])
def test_names_that_are_not_local_folders_are_refused(tmp_path: Path, name: str) -> None:
    make(tmp_path, "demo", OSS)
    with pytest.raises(ScopeError):
        load_target(name, tmp_path)


def test_target_without_benign_tests_is_refused(tmp_path: Path) -> None:
    make(tmp_path, "demo", OSS)
    (tmp_path / "demo" / "tests" / "01.bin").unlink()
    with pytest.raises(ScopeError, match="tests"):
        load_target("demo", tmp_path)
