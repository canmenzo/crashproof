# The sandbox

`crashproof/hands.py` runs on the Mac and is not sandboxed itself. It starts every untrusted step (compiler,
target, fuzzer, model-written Python, CBMC) with `sandbox-exec` and a policy that starts from `(deny default)`.

```
runs/<job>/
  hands.py  job.json      control files. The sandbox cannot read or write them.
  work/                   the only place untrusted code can see
    tmp/                  writable in every step
    bin/                  writable only while building
    corpus/ artifacts/    writable only while fuzzing
    src/ tests/ ...       read only
```

A step may:

- read the system libraries, the toolchains (Homebrew LLVM, CBMC, wasi-libc and wasmtime, Xcode's linker, SDK
  and Python), `/dev/null`, `/dev/urandom` and `work/`
- write the folders listed above for that step, and `/dev/null`
- run clang, the linkers, Python, CBMC, wasmtime, the shell and binaries inside `work/`
- signal processes in the same sandbox

It gets no network, no Mach service lookups and no other files.

The policy is a command line argument, so there is no policy file to tamper with. Output comes back through
pipes, and only the first 1 MB is kept. `hands.py` opens files under `work/` one folder at a time with
`O_NOFOLLOW`, and accepts only a regular file with a single link.

Limits per step: 64 MB per file, 256 MB of disk per run, a cap on new processes, 2 GB of memory (3 GB for
CBMC) and a wall clock. After every step the whole process group is killed.

## Tests against it

`tests/test_sandbox.py` holds harmless probes. They write marker files into a temp folder the test made and
signal a `sleep` process the test started. An early version of the sandbox failed 13 of these 15 tests.
All 15 pass now.

| what the probe tries | early version | now |
|---|---|---|
| rewrite the policy file, `hands.py` and `job.json` for the next step | worked, the next step wrote outside | refused |
| plant symbolic links, hard links and FIFOs where `hands.py` reads or writes | a file outside the run folder was overwritten, another was read back | refused |
| `SIGKILL` an outside process, look up a Mach service, leave a background child | process killed, lookup allowed, child survived | refused, and the child is gone when the step returns |
| read a marker under `/tmp`, list `/Volumes`, read `/etc/passwd` | readable | refused |
| write a 100 MB file, fill the disk, fork 400 times | possible | stopped at the limits above |

## Known gaps

- Apple has deprecated `sandbox-exec`. It may stop working in a later macOS.
- It is not a virtual machine. A kernel bug or a bug in the sandbox itself is an escape. Use a throwaway VM
  for unknown or untrusted projects.
- Apple events and LaunchServices were not probed, because a probe could open a window. Both need Mach
  lookups, which are refused, but that is an argument and not a test.
- A process that forks twice and calls `setsid` leaves its process group and is not killed with the step. It
  stays inside the sandbox until its CPU time limit stops it.
- The disk and memory limits are polled about twice a second, so a step can overshoot for a moment.
- The process cap counts every process of the user, not only this run.
- Still readable: the names and sizes of the parent folders of `work/`, the listing of `/`, and `sysctl`
  values such as the machine model.
- `hands.py` trusts `job.json`, which comes from the computer that started the job.
