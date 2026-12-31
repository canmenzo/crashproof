"""The hands. Runs on a Mac and does everything that touches untrusted code.

    python3 hands.py RUN_DIR

    RUN_DIR/
      hands.py  job.json     control files. The sandbox can neither read nor write them.
      work/                  what a step may read: sources, inputs, tests
        tmp/ bin/ corpus/ artifacts/    what a step may write, and only the steps that need it

Every compiler, target binary, generator script and prover is started inside
sandbox-exec with a policy that starts from "deny everything" (see PROFILE).
The policy is passed on the command line, so no step can rewrite it for the
next one. This script itself is not sandboxed, so it never trusts a path that
a step could have touched: it opens files under work/ without following
symlinks and takes only plain files (read_file, write_file, list_folder).

One JSON result per step is printed on stdout, then RUN_DIR is deleted.
Stdlib only and Python 3.9 compatible: this is the system Python of macOS.
"""

from __future__ import annotations

import base64
import contextlib
import itertools
import json
import os
import re
import resource
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

assert sys.platform == "darwin", "hands.py only runs on macOS"

# Undefined behaviour that touches no memory by itself is printed and the run goes on, so that it cannot hide the memory
# error behind it. Everything else stops the run. sanitizer.py sorts the messages the same way (MINOR).
MINOR_CHECKS = "shift,signed-integer-overflow,float-cast-overflow,alignment,pointer-overflow,vla-bound,bool,enum,function"
MINOR_CHECKS += ",nonnull-attribute,returns-nonnull-attribute"
SANITIZE = ["-g", "-O1", "-fno-omit-frame-pointer", "-fno-sanitize-recover=undefined", "-fsanitize-recover=" + MINOR_CHECKS]
MEMORY_MB = 2048  # resident memory of a step, all its processes together
MAX_OUTPUT = 1 << 20  # bytes kept of stdout and of stderr
MAX_INPUT = 1 << 20  # bytes read back from a file a step wrote
MAX_FILE_MB = 64  # one file written by a step
MAX_DISK_MB = 256  # everything under work/
EXTRA_PROCESSES = 256  # processes a step may add to what this user already runs
CBMC_MEMORY_MB = 3072
CBMC_CHECKS = ["--bounds-check", "--pointer-check", "--pointer-overflow-check", "--signed-overflow-check", "--div-by-zero-check"]
MAX_REPORTED_CRASHES = 40  # saved crash files that are run again for their report, a sample when there are more
STALE_SECONDS = 3600
WRITABLE = ("tmp", "bin", "corpus", "artifacts")


def xcrun(*args: str) -> str:
    return subprocess.run(["/usr/bin/xcrun", *args], capture_output=True, text=True, check=True).stdout.strip()


# Tools are looked up here, outside the sandbox, and then called by their real paths.
# /usr/bin/python3 and /usr/bin/ld are small launchers that need system services the sandbox denies.
LLVM = os.path.realpath("/opt/homebrew/opt/llvm@22")
CBMC = os.path.realpath("/opt/homebrew/opt/cbmc")
LLD = os.path.realpath("/opt/homebrew/opt/lld@22")
WASI_LIBC = os.path.realpath("/opt/homebrew/opt/wasi-libc")
WASMTIME = os.path.realpath("/opt/homebrew/opt/wasmtime")
PYTHON_HOME = os.path.realpath(sys.prefix)  # this script runs under that same Python
PYTHON = PYTHON_HOME + "/bin/python3"
LD = xcrun("-f", "ld")
TOOLCHAIN = str(Path(LD).parents[2])
SDK = os.path.realpath(xcrun("--show-sdk-path"))
CLANG = [LLVM + "/bin/clang", "--no-default-config", "-isysroot", SDK]
# The 32-bit build. AddressSanitizer has no runtime for wasm32, so clang only inserts its calls and asan32.c answers them.
# There is no compiler runtime either: code that needs one (long double, 128 bit integers) stops there, without a report.
CLANG_32 = [
    LLVM + "/bin/clang",
    "--no-default-config",
    "--target=wasm32-wasip1",
    "--sysroot=" + WASI_LIBC + "/share/wasi-sysroot",
]
CLANG_32 += ["-fuse-ld=" + LLD + "/bin/wasm-ld", "-nodefaultlibs", "-Wl,--unresolved-symbols=ignore-all"]
CLANG_32 += ["-g", "-O1", "-Xclang", "-fsanitize=kernel-address"]
for option in ("instrumentation-with-call-threshold=0", "stack=0", "globals=0", "kernel-mem-intrinsic-prefix=1"):
    CLANG_32 += ["-mllvm", "-asan-" + option]
SHELLS = ["/bin/sh", "/bin/bash", "/bin/dash"]  # libFuzzer starts its two workers through /bin/sh
HOMEBREW_LINKS = [
    "/opt/homebrew/opt/" + name for name in ("llvm@22", "lld@22", "zstd", "cbmc", "minisat", "wasi-libc", "wasmtime")
]
SYSTEM_TREES = ["/usr/lib", "/System/Library", "/System/Volumes/Preboot/Cryptexes", "/System/Cryptexes"]
READ_TREES = [*SYSTEM_TREES, TOOLCHAIN, PYTHON_HOME, SDK, *(os.path.realpath(link) for link in HOMEBREW_LINKS)]
READ_FILES = ["/", "/private/var/select/sh", "/dev/null", "/dev/urandom", "/dev/random", "/dev/zero", *SHELLS, *HOMEBREW_LINKS]

# Deny by default: no network, no talking to system services (mach-lookup), no new launchd jobs,
# no Apple events, no signals to anything outside this sandbox, no reading outside the lists below.
PROFILE = """(version 1)
(deny default)
(allow process-fork)
(allow process-exec {execute})
(allow signal (target same-sandbox))
(allow sysctl-read)
(allow file-read* {read})
(allow file-read-metadata {parents})
(allow file-write* {write})
(allow file-write-data (literal "/dev/null"))
"""


def profile(work: Path, writable: tuple[str, ...]) -> str:
    """The sandbox policy for one step. writable names the folders under work/ that this step may write."""

    def rule(kind: str, paths: list[str]) -> str:
        assert not any('"' in p for p in paths)
        return " ".join(f'({kind} "{p}")' for p in paths)

    trees = [*READ_TREES, str(work)]
    parents = sorted({str(parent) for path in trees + READ_FILES for parent in Path(path).parents})
    return PROFILE.format(
        execute=rule("subpath", [LLVM, CBMC, LLD, WASMTIME, TOOLCHAIN, PYTHON_HOME, str(work)]) + " " + rule("literal", SHELLS),
        read=rule("subpath", trees) + " " + rule("literal", READ_FILES),
        parents=rule("literal", parents),
        write=rule("subpath", [str(work / name) for name in writable]),
    )


def folder_fd(work: Path, rel: str, create: bool = False) -> int:
    """An open handle on the folder work/rel, reached without following a symlink at any step."""
    if Path(rel).is_absolute() or ".." in Path(rel).parts:
        raise OSError(f"{rel}: not inside the work folder")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(work, flags)
    for part in Path(rel).parts:
        try:
            if create:
                with contextlib.suppress(FileExistsError):
                    os.mkdir(part, 0o700, dir_fd=fd)
            deeper = os.open(part, flags, dir_fd=fd)
        finally:
            os.close(fd)
        fd = deeper
    return fd


def read_file(work: Path, rel: str) -> bytes | None:
    """The bytes of work/rel, or None unless it is one plain file that really lives inside work/.

    A step may have replaced the file with a symlink, a hard link to a file elsewhere, a folder or a pipe.
    """
    try:
        folder = folder_fd(work, str(Path(rel).parent))
        try:
            fd = os.open(Path(rel).name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
        finally:
            os.close(folder)
        with os.fdopen(fd, "rb") as f:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                return None
            return f.read(MAX_INPUT)
    except OSError:
        return None


def write_file(work: Path, rel: str, data: bytes) -> bool:
    """Create work/rel as a new file. Whatever had that name is removed first, never written through."""
    try:
        folder = folder_fd(work, str(Path(rel).parent), create=True)
        try:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(Path(rel).name, dir_fd=folder)
            fd = os.open(Path(rel).name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=folder)
        finally:
            os.close(folder)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        return True
    except OSError:
        return False


def list_folder(work: Path, rel: str, create: bool = False) -> list[str]:
    """Names in the folder work/rel, or nothing if it is not a real folder inside work/."""
    try:
        fd = folder_fd(work, rel, create)
    except OSError:
        return []
    try:
        return sorted(os.listdir(fd))
    finally:
        os.close(fd)


def group_memory_mb(pgid: int) -> float:
    """Resident memory of every process in a process group."""
    out = subprocess.run(["/bin/ps", "-axo", "pgid=,rss="], capture_output=True, text=True).stdout
    rows = (line.split() for line in out.splitlines())
    return sum(int(rss) for group, rss in rows if int(group) == pgid) / 1024


def disk_mb(folder: Path) -> float:
    """Disk space used under a folder. Symlinks are counted, not followed."""
    total = 0
    for root, folders, files in os.walk(folder):
        for name in folders + files:
            with contextlib.suppress(OSError):
                total += os.lstat(os.path.join(root, name)).st_blocks * 512
    return total / (1 << 20)


def keep_head(pipe: Any, kept: bytearray) -> None:
    """Read a pipe to its end, keep the first MAX_OUTPUT bytes and drop the rest."""
    for chunk in iter(lambda: pipe.read(65536), b""):
        kept += chunk[: MAX_OUTPUT - len(kept)]


def sandboxed(
    work: Path, cmd: list[str], seconds: float, writable: tuple[str, ...] = ("tmp",), memory_mb: int = MEMORY_MB
) -> dict[str, Any]:
    """Run cmd in the sandbox. Returns exit code, stdout, stderr and why it was killed, if it was."""
    env = {
        "PATH": LLVM + "/bin",
        "HOME": str(work / "tmp"),
        "TMPDIR": str(work / "tmp"),
        "SDKROOT": SDK,  # for the clang that CBMC starts as its preprocessor
        "ASAN_OPTIONS": "abort_on_error=0:detect_leaks=0:symbolize=1:max_allocation_size_mb=512:allocator_may_return_null=1",
        "UBSAN_OPTIONS": "print_stacktrace=1:halt_on_error=0",
        "WASMTIME_BACKTRACE_DETAILS": "1",
        "ASAN_SYMBOLIZER_PATH": LLVM + "/bin/llvm-symbolizer",
    }
    mine = subprocess.run(["/bin/ps", "-U", str(os.getuid()), "-o", "pid="], capture_output=True, text=True).stdout
    processes = len(mine.split()) + EXTRA_PROCESSES
    cpu = int(seconds) + 30

    def limits() -> None:  # runs in the child, before sandbox-exec. Limits are inherited and cannot be raised again.
        resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_FILE_MB << 20, MAX_FILE_MB << 20))
        resource.setrlimit(resource.RLIMIT_NPROC, (processes, processes))
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    proc = subprocess.Popen(
        ["/usr/bin/sandbox-exec", "-p", profile(work, writable), *cmd],
        cwd=work,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
        preexec_fn=limits,
    )
    out, err = bytearray(), bytearray()
    readers = [threading.Thread(target=keep_head, args=pair, daemon=True) for pair in ((proc.stdout, out), (proc.stderr, err))]
    for reader in readers:
        reader.start()
    deadline = time.monotonic() + seconds
    killed = ""
    checks = 0
    while proc.poll() is None and not killed:
        time.sleep(0.02)
        checks += 1
        if time.monotonic() > deadline:
            killed = "timeout"
        elif checks % 25 == 0 and group_memory_mb(proc.pid) > memory_mb:
            killed = "memory"
        elif checks % 25 == 0 and disk_mb(work) > MAX_DISK_MB:
            killed = "disk"
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(proc.pid, signal.SIGKILL)  # always: nothing the step left in its process group outlives it
    proc.wait()
    for reader in readers:
        reader.join(5)
    return {
        "exit": proc.returncode,
        "killed": killed,
        "stdout": bytes(out),
        "stderr": bytes(err).decode("utf-8", "replace").replace(str(work) + "/", ""),
    }


def build(work: Path, step: dict[str, Any]) -> dict[str, Any]:
    """Compile a source folder with ASan and UBSan. With a harness it becomes a libFuzzer binary.

    A step may name its sources, include folders and defines. Without them: every .c file in the folder.
    With bits 32 the harness is built for wasm32 with the checks of asan32.c, to run in wasmtime.
    """
    names = step.get("sources") or [name for name in list_folder(work, step["src"]) if name.endswith(".c")]
    sources = [f"{step['src']}/{name}" for name in names]
    kinds = "address,undefined"
    if "harness" in step:
        sources = [s for s in sources if not s.endswith("/main.c")] + [step["harness"]]
        kinds = "fuzzer," + kinds
    flags = ["-I" + step["src"]] + [f"-I{step['src']}/{folder}" for folder in step.get("include", [])]
    flags += ["-D" + define for define in step.get("defines", [])]
    cmd = [*CLANG, "--ld-path=" + LD, *SANITIZE, "-fsanitize=" + kinds, *flags, *sources, "-o", step["out"]]
    if step.get("bits") == 32:
        cmd = [*CLANG_32, *flags, "asan32.c", *sources, "-lc", "-o", step["out"]]
    done = sandboxed(work, cmd, 120, ("tmp", "bin"))
    stopped = f"\nthe build was stopped: {done['killed']}" if done["killed"] else ""
    return {"ok": done["exit"] == 0 and not done["killed"], "log": done["stderr"][-4000:] + stopped}


def gen(work: Path, step: dict[str, Any]) -> dict[str, Any]:
    """Run an untrusted generator script; what it writes to stdout becomes an input file."""
    done = sandboxed(work, [PYTHON, "-I", "-S", step["script"]], 10)
    # A cut-off input would test something else than the claim says, so it is not written at all.
    too_large = len(done["stdout"]) >= MAX_OUTPUT or done["killed"] == "memory"
    ok = not too_large and done["exit"] == 0 and not done["killed"] and write_file(work, step["out"], done["stdout"])
    return {"ok": ok, "too_large": too_large, "killed": done["killed"], "log": done["stderr"][-2000:]}


def wasm_report(stderr: str) -> str:
    """wasmtime's backtrace, rewritten to look like a sanitizer report.

    A trap that asan32.c did not cause, like a division by zero, gets a report of its own. An "unreachable"
    is left alone: that is abort(), or a function this build does not have.
    """
    trap = re.search(r"wasm trap: (.+)$", stderr, re.M)
    if trap and "AddressSanitizer" not in stderr and "unreachable" not in trap[1]:
        stderr = f"ERROR: AddressSanitizer: {trap[1]}\nSUMMARY: AddressSanitizer: {trap[1].replace(' ', '-')}\n{stderr}"
    # No line number where the compiler merged code, and no file at all for a function of the C library.
    frame = re.compile(r"^ +(?:\d+:\s+(0x[0-9a-f]+))? +- (.+)(?:\n +at (\S+?)(:\d+:\d+)?)?$", re.M)
    number = itertools.count()
    return frame.sub(lambda m: f"    #{next(number)} {m[1] or '0x0'} in {m[2]} {m[3] or 'libc'}{m[4] or ':0'}", stderr)


def run_target(work: Path, step: dict[str, Any], binary: str, inputs: list[str], seconds: float) -> dict[str, Any]:
    """Run a built target on input files, natively or in wasmtime when the step has bits 32.

    A clean 32-bit run is repeated to look for reads of memory that was never written. It counts only
    when it shows with two different fill values, see asan32.c. With env in the step it runs once, with that.
    """
    if step.get("bits") == 32:
        runs = []
        for fill in [step["env"]] if "env" in step else [[], ["--env=FILL=190"], ["--env=FILL=65"]]:
            write_file(work, "tmp/dev/null", b"")  # harnesses print to /dev/null. Here that is a plain file, emptied each run.
            cmd = [WASMTIME + "/bin/wasmtime", "run", "--dir=.", "--dir=tmp/dev::/dev", *fill, binary, *inputs]
            runs.append(sandboxed(work, cmd, seconds))
            if (runs[-1]["exit"] == 0) == bool(fill):  # a real error, or no unwritten memory
                break
        done = runs[-1] if runs[-1]["exit"] else runs[0]
        return {**done, "stderr": wasm_report(done["stderr"])}
    limits = ["-timeout=5", "-rss_limit_mb=1024"] if step.get("fuzzer", True) else []
    return sandboxed(work, ["./" + binary, *limits, *inputs], seconds)


def run_inputs(work: Path, step: dict[str, Any]) -> dict[str, Any]:
    """Run a binary on input files: one process per file, or all files in one process (batch)."""
    data = {name: read_file(work, name) for name in step["inputs"]}
    inputs = [name for name in step["inputs"] if data[name] is not None]
    groups = [inputs] if step.get("batch") else [[i] for i in inputs]
    runs = []
    for group in groups:
        done = run_target(work, step, step["bin"], group, 20 + len(group))
        one = len(group) == 1
        runs.append(
            {
                "input": group[0] if one else "",
                "input_b64": base64.b64encode(data[group[0]] or b"").decode() if one else "",
                "exit": done["exit"],
                "killed": done["killed"],
                "stdout_b64": base64.b64encode(done["stdout"]).decode(),
                "stderr": done["stderr"][-60000:],
            }
        )
    return {"runs": runs, "missing": [i for i in step["inputs"] if i not in inputs]}


def rerun(work: Path, step: dict[str, Any], binary: str, name: str) -> str:
    """The sanitizer report of one input, if there is one."""
    return str(run_target(work, step, binary, [name], 20)["stderr"][-60000:])


def fuzz(work: Path, step: dict[str, Any]) -> dict[str, Any]:
    """A short libFuzzer pass with 2 jobs. The first 40 crashes it saves are run once more to get their reports."""
    list_folder(work, step["seeds"], create=True)
    cmd = [
        "./" + step["bin"],
        "-fork=2",
        "-ignore_crashes=1",
        f"-max_total_time={step['seconds']}",
        "-artifact_prefix=artifacts/",
        "-rss_limit_mb=1024",
        "-timeout=5",
        "-max_len=4096",
        "corpus",
        step["seeds"],
    ]
    done = sandboxed(work, cmd, step["seconds"] + 60, ("tmp", "corpus", "artifacts"))
    saved = list_folder(work, "artifacts")
    crashes = []
    for name in saved[:MAX_REPORTED_CRASHES]:
        data = read_file(work, "artifacts/" + name)
        if data is None:
            continue
        crash = {"input_b64": base64.b64encode(data).decode(), "stderr": rerun(work, step, step["bin"], "artifacts/" + name)}
        if "baseline" in step:  # the same input on a second build, to see whether the crash was there before a patch
            crash["baseline_stderr"] = rerun(work, step, step["baseline"], "artifacts/" + name)
        crashes.append(crash)
    # What the fuzzer printed is lost in its workers. One run over the inputs it kept shows every minor warning once.
    # Without a file to run, libFuzzer would start to fuzz.
    corpus = ["corpus/" + name for name in list_folder(work, "corpus")]
    kept = run_target(work, step, step["bin"], corpus, 60)["stderr"] if corpus else ""
    result = {"crashes": crashes, "saved": len(saved), "killed": done["killed"], "log": done["stderr"][-1500:]}
    return {**result, "corpus_stderr": kept}


def sweep(work: Path, step: dict[str, Any]) -> dict[str, Any]:
    """Run many inputs through a target, in one process if it is a fuzz binary. After a crash, go on behind it.

    Returns every crash with its report, and with the report of the same input on a baseline build.
    """
    left = [name for name in step["inputs"] if read_file(work, name) is not None]
    crashes: list[dict[str, str]] = []
    killed = ""
    while left and not killed:
        group = left[:1] if step.get("bits") == 32 else left  # asan32.c never gives memory back
        done = run_target(work, step, step["bin"], group, 20 + len(group))
        killed = done["killed"]
        if done["exit"] == 0 and not killed:
            left = left[len(group) :]
            continue
        started = re.findall(r"^Running: (\S+)$", done["stderr"], re.M)  # libFuzzer prints this before each input
        if killed or not started or started[-1] not in left:
            killed = killed or "did not run"
            break
        name = started[-1]
        crashes.append({"stderr": done["stderr"][-60000:], "baseline_stderr": rerun(work, step, step["baseline"], name)})
        left = left[left.index(name) + 1 :]
    return {"crashes": crashes, "saved": len(crashes), "killed": killed}


def refuse(work: Path, step: dict[str, Any]) -> dict[str, Any]:
    """Run every input with its first memory request refused, then with its second, and so on. 32-bit builds only.

    Returns the runs that ended in a report, each with a trace of the request that was refused.
    """
    crashes: list[dict[str, Any]] = []
    tried, complete = 0, True
    left = list(step["inputs"])
    deadline = time.monotonic() + step["seconds"]
    for number in itertools.count(1):
        for name in list(left):
            if time.monotonic() > deadline:
                return {"crashes": crashes, "tried": tried, "complete": False}
            env = [f"--env=REFUSE={number}"]
            done = run_target(work, {**step, "env": env}, step["bin"], [name], 10)
            if "REFUSED a memory request" not in done["stderr"]:  # it makes fewer requests than that, or did not run
                left.remove(name)
                complete = complete and done["exit"] == 0
                continue
            tried += 1
            if "ERROR: AddressSanitizer" in done["stderr"]:
                asked = run_target(work, {**step, "env": [*env, "--env=STOP=1"]}, step["bin"], [name], 10)
                crash = {"input": name, "number": number, "stderr": done["stderr"][-20000:]}
                crashes.append({**crash, "request_stderr": asked["stderr"][-20000:]})
        if not left:
            break
    return {"crashes": crashes, "tried": tried, "complete": complete}


def cbmc(work: Path, step: dict[str, Any]) -> dict[str, Any]:
    """Bounded model checking with CBMC, starting from the function proof() of a harness file."""
    skip = {"main.c", *step["leave_out"]}
    sources = [f"{step['src']}/{name}" for name in list_folder(work, step["src"]) if name.endswith(".c") and name not in skip]
    bound = ["--unwind", str(step["unwind"]), "--unwinding-assertions"]  # a loop bound that is too small fails the run
    cmd = [
        CBMC + "/bin/cbmc",
        *sources,
        step["harness"],
        "-I",
        step["src"],
        "--function",
        "proof",
        *bound,
        *CBMC_CHECKS,
        "--trace",
    ]
    done = sandboxed(work, cmd, step["seconds"], memory_mb=CBMC_MEMORY_MB)
    return {
        "exit": done["exit"],
        "killed": done["killed"],
        "output": done["stdout"].decode("utf-8", "replace"),
        "log": done["stderr"][-4000:],
    }


OPS = {"build": build, "gen": gen, "run": run_inputs, "fuzz": fuzz, "sweep": sweep, "refuse": refuse, "cbmc": cbmc}


def main() -> None:
    run = Path(sys.argv[1]).resolve()
    work = run / "work"
    try:
        for old in run.parent.iterdir():
            with contextlib.suppress(OSError):
                if old != run and time.time() - old.stat().st_mtime > STALE_SECONDS:
                    shutil.rmtree(old, ignore_errors=True)
        steps = json.loads((run / "job.json").read_text())
        for name in WRITABLE:  # made here, before anything untrusted has run
            (work / name).mkdir(parents=True, exist_ok=True)
        json.dump([OPS[step["op"]](work, step) for step in steps], sys.stdout)
    finally:
        shutil.rmtree(run, ignore_errors=True)


if __name__ == "__main__":
    main()
