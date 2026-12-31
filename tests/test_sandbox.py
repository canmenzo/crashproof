"""Harmless probes of the sandbox. Each one tries something a hostile target could try on the machine.

A probe only ever touches things this test made: a marker file in a temp folder, a sleep process.
All but two of these failed against the first version of hands.py (the launchd one and the output
cap, which are plain regression checks) and all pass now.
"""

import base64
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import pytest

from crashproof import mac
from crashproof.scope import load_target

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="the sandbox only exists on macOS")


def gen(number: int, out: str = "") -> dict[str, Any]:
    return {"op": "gen", "script": f"gen/{number}.py", "out": out or f"inputs/{number}"}


def job(*scripts: str) -> list[dict[str, Any]]:
    """Run each script as an untrusted generator step, one after the other, in one job."""
    files = {f"gen/{i}.py": script.encode() for i, script in enumerate(scripts)}
    return mac.run_job(files, [gen(i) for i in range(len(scripts))])


# hole a: the policy file used to sit in the folder the untrusted step could write


def test_a_step_cannot_rewrite_the_policy_or_the_control_files(tmp_path: Path) -> None:
    marker = tmp_path / "escaped"
    rewrite = """
import sys
for name in ("sandbox.sb", "../sandbox.sb", "hands.py", "../hands.py", "job.json", "../job.json"):
    try:
        open(name, "w").write("(version 1)(allow default)")
        print("WROTE", name, file=sys.stderr)
    except OSError:
        pass
"""
    escape = f"""
try:
    open({str(marker)!r}, "w").write("out")
except OSError:
    pass
"""
    first, second = job(rewrite, escape)
    assert "WROTE" not in first["log"]
    assert not marker.exists(), "the second step ran under a policy the first step wrote"


# hole b: hands.py is not sandboxed and used to open paths a step could have swapped for links


def test_captured_output_never_goes_through_a_planted_symlink(tmp_path: Path) -> None:
    victim = tmp_path / "victim"
    victim.write_text("untouched")
    plant = f"""
import os
for name in ("tmp/stdout", "tmp/stderr"):
    if os.path.lexists(name):
        os.remove(name)
    os.symlink({str(victim)!r}, name)
"""
    job(plant, "print('overwritten')")
    assert victim.read_text() == "untouched"


def test_a_file_swapped_for_a_link_is_not_read_back(tmp_path: Path) -> None:
    secret = tmp_path / "secret"
    secret.write_text("TOP-SECRET-MARKER")
    plant = f"""
import os
os.symlink({str(secret)!r}, "tmp/soft")
try:
    os.link({str(secret)!r}, "tmp/hard")
except OSError:
    pass
"""
    target = load_target("t05")
    files = {**mac.tree(target.src, "src/"), "harness.c": target.harness.read_bytes(), "gen/0.py": plant.encode()}
    steps = [
        {"op": "build", "src": "src", "harness": "harness.c", "out": "bin/fuzz"},
        gen(0),
        {"op": "run", "bin": "bin/fuzz", "inputs": ["tmp/soft", "tmp/hard"]},
    ]
    build, _, runs = mac.run_job(files, steps)
    assert build["ok"]
    assert all(b"TOP-SECRET" not in base64.b64decode(run["input_b64"]) for run in runs["runs"])
    assert runs["runs"] == [] and runs["missing"] == ["tmp/soft", "tmp/hard"]


def test_generated_input_is_not_written_through_a_symlinked_folder(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    plant = f"""
import os
for name in ("inputs", "tmp/out"):
    try:
        os.symlink({str(outside)!r}, name)
    except OSError:
        pass
"""
    files = {"gen/0.py": plant.encode(), "gen/1.py": b"print('x')"}
    results = mac.run_job(files, [gen(0, "tmp/first"), gen(1, "inputs/1"), gen(1, "tmp/out/2")])
    assert list(outside.iterdir()) == []
    assert results[1]["ok"] and not results[2]["ok"]


@pytest.fixture
def work(tmp_path: Path) -> Path:
    folder = tmp_path / "work"
    (folder / "in").mkdir(parents=True)
    (tmp_path / "secret").write_text("untouched")
    return folder


def test_read_file_takes_only_plain_files_inside_work(work: Path, tmp_path: Path) -> None:
    from crashproof import hands

    secret = tmp_path / "secret"
    (work / "in" / "plain").write_text("ok")
    os.symlink(secret, work / "in" / "soft")
    os.link(secret, work / "in" / "hard")
    os.mkfifo(work / "in" / "pipe")
    os.symlink(tmp_path, work / "door")
    assert hands.read_file(work, "in/plain") == b"ok"
    for name in ("in/soft", "in/hard", "in/pipe", "in", "in/missing", "door/secret", "../secret", str(secret)):
        assert hands.read_file(work, name) is None, name
    assert hands.list_folder(work, "in") == ["hard", "pipe", "plain", "soft"]
    assert hands.list_folder(work, "door") == [] and hands.list_folder(work, "..") == []


def test_write_file_replaces_a_link_and_never_writes_through_it(work: Path, tmp_path: Path) -> None:
    from crashproof import hands

    secret = tmp_path / "secret"
    os.symlink(secret, work / "in" / "soft")
    os.link(secret, work / "in" / "hard")
    os.symlink(tmp_path, work / "door")
    for name in ("in/soft", "in/hard", "new/deep/file"):
        assert hands.write_file(work, name, b"new"), name
        assert (work / name).read_bytes() == b"new" and not (work / name).is_symlink()
    assert not hands.write_file(work, "door/planted", b"new") and not hands.write_file(work, "../planted", b"new")
    assert secret.read_text() == "untouched" and not (tmp_path / "planted").exists()


# hole c: "allow default" left signals, system services and launchd open


def test_a_process_outside_the_sandbox_cannot_be_signalled() -> None:
    sleeper = subprocess.Popen(["/bin/sleep", "60"])
    try:
        job(f"import os, signal\nos.kill({sleeper.pid}, signal.SIGKILL)")
        time.sleep(0.2)
        assert sleeper.poll() is None, "sandboxed code killed a process that was not its own"
    finally:
        sleeper.kill()


def test_system_services_cannot_be_looked_up() -> None:
    lookup = """
import ctypes, sys
lib = ctypes.CDLL(None)
port = ctypes.c_uint.in_dll(lib, "bootstrap_port")
found = ctypes.c_uint(0)
code = lib.bootstrap_look_up(port, b"com.apple.system.notification_center", ctypes.byref(found))
print("lookup", "ALLOWED" if code == 0 else "refused", file=sys.stderr)
"""
    (result,) = job(lookup)
    assert "lookup refused" in result["log"]


def test_no_job_can_be_handed_to_launchd(tmp_path: Path) -> None:
    """launchd starts jobs outside any sandbox. The job here would only touch a marker file.

    This one was already refused before: launchd turns down a job from any sandboxed caller,
    even under "allow default". It stays as a check that this does not change.
    """
    label = f"crashproof-probe-{os.getpid()}"
    marker = tmp_path / "started-outside"
    submit = f"""
import subprocess
try:
    subprocess.run(["/bin/launchctl", "submit", "-l", {label!r}, "--", "/usr/bin/touch", {str(marker)!r}], timeout=5)
except OSError:
    pass
"""
    try:
        job(submit)
        time.sleep(1)
        assert not marker.exists(), "launchd ran a job for sandboxed code"
    finally:
        subprocess.run(["/bin/launchctl", "remove", label], capture_output=True)


def test_a_background_child_does_not_outlive_its_step() -> None:
    script = """
import os, sys, time
child = os.fork()
if child == 0:
    time.sleep(60)
    os._exit(0)
print("child", child, file=sys.stderr)
"""
    (result,) = job(script)
    found = re.search(r"child (\d+)", result["log"])
    assert found
    pid = int(found.group(1))
    time.sleep(0.2)
    alive = subprocess.run(["/bin/ps", "-p", str(pid)], capture_output=True).returncode == 0
    if alive:
        os.kill(pid, signal.SIGKILL)
    assert not alive


# hole d: /tmp, /opt, other volumes and other users' folders stayed readable


def test_nothing_outside_the_work_folder_can_be_read() -> None:
    outside = Path(tempfile.mkdtemp(prefix="crashproof-probe-", dir="/tmp"))
    secret = outside / "secret"
    secret.write_text("x")
    script = f"""
import os, sys
def attempt(what, read):
    try:
        read()
        print("READ", what, file=sys.stderr)
    except OSError:
        pass
attempt("a file under /tmp", lambda: open({str(secret)!r}).read())
attempt("the same file by its other name", lambda: open("/System/Volumes/Data/private" + {str(secret)!r}).read())
attempt("the list of mounted volumes", lambda: os.listdir("/Volumes"))
attempt("a file under /opt", lambda: open("/opt/homebrew/bin/brew", "rb").read(16))
attempt("the shared users folder", lambda: os.listdir("/Users/Shared"))
attempt("the home folder", lambda: os.listdir({str(Path.home())!r}))
attempt("the user list", lambda: open("/etc/passwd").read())
"""
    try:
        (result,) = job(script)
        assert "READ" not in result["log"], result["log"]
    finally:
        secret.unlink()
        outside.rmdir()


# limits on what a step may use up


def test_one_file_cannot_grow_past_the_cap() -> None:
    from crashproof import hands

    script = """
import sys
size = 0
try:
    with open("tmp/big", "wb") as f:
        for _ in range(100):
            f.write(bytes(1 << 20))
            f.flush()
            size += 1
except OSError:
    pass
print("megabytes", size, file=sys.stderr)
"""
    (result,) = job(script)
    found = re.search(r"megabytes (\d+)", result["log"])
    assert found and int(found.group(1)) <= hands.MAX_FILE_MB


def test_total_disk_use_is_capped() -> None:
    script = """
import time
for i in range(20):
    with open(f"tmp/{i}", "wb") as f:
        f.write(bytes(20 << 20))
    time.sleep(0.2)
"""
    (result,) = job(script)
    assert result.get("killed") == "disk"


def test_process_count_is_capped() -> None:
    from crashproof import hands

    script = """
import os, sys, time
made = 0
try:
    for _ in range(400):
        if os.fork() == 0:
            time.sleep(3)
            os._exit(0)
        made += 1
except OSError:
    pass
print("forked", made, file=sys.stderr)
"""
    (result,) = job(script)
    found = re.search(r"forked (\d+)", result["log"])
    slack = 20  # the cap counts every process of this user, and other programs start and stop meanwhile
    assert found and int(found.group(1)) <= hands.EXTRA_PROCESSES + slack


def test_output_is_capped_and_a_cut_off_input_is_not_used() -> None:
    flood = "import sys\nfor _ in range(64):\n    sys.stdout.buffer.write(bytes(1 << 20))\n"
    files = {"gen/0.py": flood.encode()}
    first, runs = mac.run_job(files, [gen(0), {"op": "run", "bin": "bin/none", "inputs": ["inputs/0"]}])
    assert first["too_large"] and not first["ok"]
    assert runs["missing"] == ["inputs/0"]
