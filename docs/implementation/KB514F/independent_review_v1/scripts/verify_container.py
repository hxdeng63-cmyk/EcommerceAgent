# -*- coding: utf-8 -*-
"""KB514F-review-1: live container verification. docker inspect + READ-ONLY exec only
(sha256sum/stat/base64/cat/grep/getent/id/which/ls). No writes inside the container; writes only under C."""
import base64, datetime, hashlib, json, pathlib, subprocess
REPO = pathlib.Path(r"E:\python\code\MultiAgent")
C = pathlib.Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514f_pro_review_v1")
OUT = C / "out"
CTR = "docker-ragflow-cpu-1"; DOMAIN = "api.siliconflow.cn"
EXP = {"id": "c52400842a7da1ffa61f2107a8da3738cae8e7e4748743428c05962275fb66e5",
       "image": "sha256:7b19d2fa2327bd4e5d9a313b48ae3023fac8703d67592a4031d3979cda9551d5",
       "started_at": "2026-12-14T14:25:10", "after_sha": "dcd3d085cbb2dba544f3b2f336356d46e7770541c854b446b4fd472d99138b78",
       "before_sha": "d2b3a79f8c755722ec49daf6db9d888118c9e0f72bbd7fd3b13fc1d81c85e4d0"}
R = {"record_type": "kb514f_review_container_check", "review_id": "KB514F-review-1", "reviewer_session": "session-5acea025-f364-45a7-a811-3fa812d4afc4",
     "observed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "steps": []}
def run(args, timeout=60):
    p = subprocess.run(args, capture_output=True, timeout=timeout)
    return p.returncode, p.stdout.decode("utf-8", "replace").strip(), p.stderr.decode("utf-8", "replace").strip()
def x(cmd):
    """read-only exec inside container"""
    return run(["docker", "exec", CTR, "sh", "-c", cmd])
# --- inspect (host side, read-only) ---
fmt = '{"Id":"{{.Id}}","Name":"{{.Name}}","Image":"{{.Image}}","ConfigImage":"{{.Config.Image}}","State":"{{.State.Status}}","StartedAt":"{{.State.StartedAt}}","FinishedAt":"{{.State.FinishedAt}}","RestartCount":{{.RestartCount}},"Created":"{{.Created}}","Pid":{{.State.Pid}},"HostsPath":"{{.HostsPath}}","ResolvConfPath":"{{.ResolvConfPath}}","HostnamePath":"{{.HostnamePath"}}'
rc, o, e = run(["docker", "inspect", "--format", fmt, CTR]); ins = json.loads(o) if rc == 0 else {"error": e}
R["inspect"] = ins
R["inspect_checks"] = {"id_match": ins.get("Id") == EXP["id"], "image_match": ins.get("Image") == EXP["image"], "running": ins.get("State") == "running",
    "started_at_prefix_match": str(ins.get("StartedAt", "")).startswith(EXP["started_at"]), "restart_count": ins.get("RestartCount"), "restart_count_zero": ins.get("RestartCount") == 0,
    "started_before_apply_2026-12-15T01:40:53Z": str(ins.get("StartedAt", "")) < "2026-12-15T01:40:53Z"}
# docker ps (all containers: state + creation times, to confirm nothing else was restarted around the apply window)
rc, o, e = run(["docker", "ps", "-a", "--format", "{{.Names}}\t{{.Status}}\t{{.CreatedAt}}\t{{.ID}}"])
R["docker_ps_all"] = [l for l in o.splitlines() if l.strip()]
# --- /etc/hosts live bytes ---
rc, sha_c, e = x("sha256sum /etc/hosts"); R["sha256sum_in_container"] = sha_c
rc, st, e = x("stat -c 'uid=%u gid=%g mode=%a size=%s inode=%i mtime=%Y' /etc/hosts"); R["stat_in_container"] = st
rc, b64, e = x("base64 -w0 /etc/hosts"); live = base64.b64decode(b64, validate=True)
rc, cat, e = x("cat /etc/hosts"); R["cat_in_container"] = cat
rc, gr, e = x(f"grep -n -i '{DOMAIN}' /etc/hosts || true"); R["grep_domain_lines"] = gr
after_frozen = (REPO / "Temp/kb514_author/KB514F/hosts_after.intended.bin").read_bytes()
before_frozen = (REPO / "Temp/kb514_author/KB514F/hosts_before.bin").read_bytes()
live_sha = hashlib.sha256(live).hexdigest()
R["hosts_live"] = {"bytes": len(live), "sha256": live_sha, "matches_frozen_after_bytes": live == after_frozen, "sha_matches_expected_after": live_sha == EXP["after_sha"],
    "prefix_is_before_bytes": live[:len(before_frozen)] == before_frozen, "appended_repr": repr(live[len(before_frozen):]),
    "domain_line_count": sum(1 for l in live.decode("utf-8", "replace").splitlines() if DOMAIN in l and not l.lstrip().startswith("#")),
    "domain_lines": [l for l in live.decode("utf-8", "replace").splitlines() if DOMAIN in l and not l.lstrip().startswith("#")],
    "marker_lines": [l for l in live.decode("utf-8", "replace").splitlines() if "KB514F" in l],
    "no_198.18_or_198.15_in_file": not any(tok in live.decode("utf-8", "replace") for tok in ("198.18.", "198.15."))}
R["stat_checks"] = {"uid0_gid0_mode644": st.startswith("uid=0 gid=0 mode=644"), "size_319": "size=319" in st, "inode_476621": "inode=476621" in st}
# --- mountinfo: confirm /etc/hosts is a bind mount from the container dir (so restart keeps it, recreate drops it) ---
rc, mi, e = x("grep ' /etc/hosts ' /proc/self/mountinfo || true"); R["mountinfo_hosts"] = mi
# --- resolution inside container (what the application sees via NSS) ---
rc, gh, e = x(f"getent hosts {DOMAIN}"); R["getent_hosts"] = gh
rc, ga, e = x(f"getent ahostsv4 {DOMAIN}"); R["getent_ahostsv4"] = ga
ips = sorted({l.split()[0] for l in gh.splitlines() if l.strip()} | {l.split()[0] for l in ga.splitlines() if l.strip()})
R["resolved_ips_in_container"] = ips
R["resolution_checks"] = {"only_47.238.75.100": ips == ["47.238.75.100"], "no_fakeip_198.18_15": not any(i.startswith(("198.18.", "198.15.")) for i in ips)}
# negative control: a domain NOT in /etc/hosts must still go through the container resolver (shows files-then-dns order and the original blocker path)
rc, gh2, e = x("getent hosts www.siliconflow.cn"); R["getent_control_www"] = gh2
rc, rc_conf, e = x("cat /etc/resolv.conf"); R["resolv_conf_in_container"] = rc_conf
rc, nss, e = x("cat /etc/nsswitch.conf 2>/dev/null || echo '(no nsswitch.conf)'"); R["nsswitch"] = nss
# --- tool inventory (explains why container-side TLS was not probed) ---
rc, tools, e = x("for t in python3 python perl curl wget openssl dig nslookup host getent sha256sum stat base64; do printf '%s=' $t; command -v $t || echo MISSING; done"); R["tool_inventory"] = tools
rc, perlssl, e = x("perl -MIO::Socket::SSL -e 'print qq(SSL_OK)' 2>&1 | head -c 200"); R["perl_io_socket_ssl"] = perlssl[:200]
rc, uid, e = x("id -u"); R["exec_uid"] = uid
# --- other containers untouched: compare StartedAt to the apply window ---
others = []
for line in R["docker_ps_all"]:
    name = line.split("\t")[0]
    rc, so, e = run(["docker", "inspect", "--format", "{{.State.StartedAt}} {{.RestartCount}}", name])
    others.append({"name": name, "startedAt_restartCount": so})
R["all_containers_started_restart"] = others
R["all_pass"] = (all(R["inspect_checks"].values()) and R["hosts_live"]["matches_frozen_after_bytes"] and R["hosts_live"]["sha_matches_expected_after"]
    and R["hosts_live"]["prefix_is_before_bytes"] and R["hosts_live"]["domain_line_count"] == 1 and R["hosts_live"]["no_198.18_or_198.15_in_file"]
    and all(R["stat_checks"].values()) and all(R["resolution_checks"].values()))
(OUT / "container_check.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: R[k] for k in ("inspect", "inspect_checks", "sha256sum_in_container", "stat_in_container", "stat_checks", "hosts_live", "mountinfo_hosts",
    "getent_hosts", "getent_ahostsv4", "resolved_ips_in_container", "resolution_checks", "getent_control_www", "resolv_conf_in_container", "nsswitch",
    "tool_inventory", "perl_io_socket_ssl", "exec_uid", "all_containers_started_restart", "all_pass")}, ensure_ascii=False, indent=1))
