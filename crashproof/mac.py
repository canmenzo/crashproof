"""Ships a job to the Mac that builds and runs the code, and returns its results.

A job is a set of files plus a list of steps for hands.py. On a Mac it runs in
place; from any other system it goes over ssh to the ssh_host in crashproof.toml.
Jobs run one at a time so that fuzzing never uses more than 2 jobs on that machine.

The job's files land in RUN_DIR/work/, the only folder the sandbox can see.
hands.py and job.json sit one level up, out of its reach.
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
import tarfile
import threading
import time
import tomllib
from pathlib import Path
from typing import Any

from crashproof import ledger

SETTINGS = tomllib.loads((ledger.ROOT / "crashproof.toml").read_text(encoding="utf-8"))["mac"]
RUNS = SETTINGS["remote_folder"] + "/runs"
REMOTE = f"mkdir -p {RUNS} && D=$(mktemp -d {RUNS}/XXXXXXXX) && tar xzf - -C $D && /usr/bin/python3 $D/hands.py $D"
HANDS = Path(__file__).with_name("hands.py")
ASAN32 = {"asan32.c": Path(__file__).with_name("asan32.c").read_bytes()}  # what a 32-bit build step needs in its job
one_at_a_time = threading.Lock()


class MacUnavailable(Exception):
    """ssh dropped or timed out. Nothing is lost: try the same job again later."""


def pack(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mtime = int(time.time())
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def run_job(files: dict[str, bytes], steps: list[dict[str, Any]], wall: float = 600) -> list[dict[str, Any]]:
    """Run steps on the Mac with these files in the run directory. One result per step."""
    inside = {"work/" + name: data for name, data in files.items()}
    payload = pack({**inside, "hands.py": HANDS.read_bytes(), "job.json": json.dumps(steps).encode()})
    local, host = sys.platform == "darwin", SETTINGS["ssh_host"]
    if not local and not host:
        raise SystemExit("not a Mac: set ssh_host in crashproof.toml to one you can reach over ssh")
    cmd = ["bash", "-c", REMOTE] if local else ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", host, REMOTE]
    start = time.monotonic()
    with one_at_a_time:
        try:
            proc = subprocess.run(cmd, input=payload, capture_output=True, timeout=wall, cwd=Path.home())
        except subprocess.TimeoutExpired as err:
            raise MacUnavailable(f"no answer from the Mac in {wall:.0f}s") from err
        finally:
            ledger.log("mac", seconds=round(time.monotonic() - start, 1))
    if proc.returncode == 255:
        raise MacUnavailable(proc.stderr.decode("utf-8", "replace").strip()[-300:])
    if proc.returncode != 0:
        raise RuntimeError("hands.py failed: " + proc.stderr.decode("utf-8", "replace")[-2000:])
    results: list[dict[str, Any]] = json.loads(proc.stdout)
    return results


def tree(folder: Path, prefix: str) -> dict[str, bytes]:
    """Every file of a folder, keyed by its path under prefix."""
    return {
        prefix + path.relative_to(folder).as_posix(): path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file()
    }
