# Dormant Stage B pointer replay

The simulator and process driver use synthetic packages, owners, registry records, pointers, and sessions in disposable fixture roots. The C08 distribution decision places Stage B outside the public package and requires independent review of the exact repaired files.

Run with CPython 3.12 and the standard library. Authenticate the runner and simulator against the reviewed freeze before supplying the simulator digest.

```powershell
python -I -B -S -X utf8 stage-b/run_stage_b.py --sha256 <reviewed-simulator-sha256>
```

The runner checks the simulator's regular-file origin, hashes one captured byte buffer, compiles that buffer, and uses it to make each scenario copy. Every child starts the base interpreter with a bootstrap provided by the reviewed runner. The bootstrap checks that child's physical source origin and captures, hashes, and compiles its own buffer. A changed source fails the check before compilation. The process report records the interpreter, loaded Windows Python DLL, executable and DLL hashes, source origins, and capture hashes. Fresh replay evidence goes under `stage-b/runs`.

Writers serialize on a fixture-local OS lease and retain the lease until the process exits. The intent binds the exact request bytes, coordination-file identity, writer marker and its file identity, and both pointer tuples. A successful writer checks the owner and exact pointer readback before writing a completion receipt bound to the intent and pointer. A crash leaves the marker available for a fresh recovery process to match to the intent. Recovery takes a read-only lease, validates both packages and the request and pointer tuples, and rechecks the captured files before certifying an outcome. A live process, foreign or changed marker, or missing ownership evidence produces a refusal with any pointer observation recorded separately. Recovery writes zero files and preserves existing markers. The driver can remove a crash fixture's marker after matching it to the exact child exit and intent.

The replay retains switch and rollback contention, stale and ABA refusal, complete-generation readers, identity and package drift, interrupted preparation, both crash points, readback refusal, and existing session preservation. The new cases cover live and unresolved ownership, completion evidence, complete request and tuple checks, and verified source capture. File `fsync`, atomic replacement, and exact readback are exercised on the recorded Windows host. Windows directory `fsync`, physical power-loss durability, and production filesystem behavior remain unverified.
