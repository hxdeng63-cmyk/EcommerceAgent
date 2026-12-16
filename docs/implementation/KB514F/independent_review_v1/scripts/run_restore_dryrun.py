# -*- coding: utf-8 -*-
"""KB514F-review-1: execute the author's FROZEN restore_hosts.py --dry-run byte-for-byte, with every write under the
frozen Temp/kb514_author/KB514F directory redirected to C (the script writes restore_dryrun.json even in dry-run).
Guards: frozen dir hashed before/after; any write attempt anywhere else under the repo is refused; nothing is written to E."""
import datetime, hashlib, json, pathlib, runpy, sys
FROZEN = pathlib.Path(r"E:\python\code\MultiAgent\Temp\kb514_author\KB514F").resolve()
REPO = pathlib.Path(r"E:\python\code\MultiAgent").resolve()
C = pathlib.Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514f_pro_review_v1").resolve()
REDIR = C / "redirect"; REDIR.mkdir(exist_ok=True)
_orig_wb = pathlib.Path.write_bytes
writes = []
def _target(self):
    r = self.resolve()
    if r == FROZEN or FROZEN in r.parents: return REDIR / r.relative_to(FROZEN)
    if r == REPO or REPO in r.parents: raise PermissionError(f"review guard: refuse write under repo: {r}")
    return None
def _wb(self, data):
    t = _target(self); writes.append(str(self))
    if t is not None: t.parent.mkdir(parents=True, exist_ok=True); return _orig_wb(t, data)
    return _orig_wb(self, data)
pathlib.Path.write_bytes = _wb
snap = lambda: {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in FROZEN.iterdir() if p.is_file()}
before_h = snap()
script_sha_before = hashlib.sha256((FROZEN / "restore_hosts.py").read_bytes()).hexdigest()
sys.argv = ["restore_hosts.py", "--dry-run"]
rc = 0
try: runpy.run_path(str(FROZEN / "restore_hosts.py"), run_name="__main__")
except SystemExit as e: rc = e.code
after_h = snap()
rep = {"record_type": "kb514f_review_restore_dryrun_wrapper", "review_id": "KB514F-review-1", "reviewer_session": "session-5acea025-f364-45a7-a811-3fa812d4afc4",
       "at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "script_sha256": script_sha_before,
       "script_sha_matches_frozen_manifest": script_sha_before == "cdaeb8359424d45707af313df2b35d83ecffe3b1d2654fb88b958a0c55837511",
       "exit_code": rc, "writes_attempted": writes, "redirected_files": [str(p) for p in REDIR.rglob("*") if p.is_file()],
       "frozen_dir_file_count": len(after_h), "frozen_dir_unchanged": before_h == after_h,
       "frozen_restore_dryrun_json_sha": after_h.get("restore_dryrun.json"), "frozen_restore_dryrun_sha_matches_manifest": after_h.get("restore_dryrun.json") == "d190d2085ae1ad2b78066f3afae1d400185252517d2848b23f93930f4e4246ea"}
(C / "out" / "restore_dryrun_wrapper.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
print("\n=== WRAPPER REPORT ===")
print(json.dumps(rep, ensure_ascii=False, indent=1))
