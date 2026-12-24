"""Exact public-source snapshots before M5 review/repair; never rewrites sources."""

import json
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import m4_gate as g


def main():
    stage, label = sys.argv[1:3]
    assert stage.startswith("M5-") and label.replace("_", "").replace("-", "").isalnum()
    root = g.ROOT
    destination = root / "docs/implementation/runtime/M5_snapshots" / stage / label
    assert not (destination / "manifest.json").exists(), "Snapshot already sealed"
    paths = set()
    for relative in [
        f"docs/implementation/{stage}",
        "config/contracts/commerce_m5",
        "agent/commerce",
        "api/static/commerce",
        "knowledge/generated/commerce_m5",
        "prompt/commerce",
        "evaluation/commerce",
    ]:
        base = root / relative
        if base.exists():
            paths.update(
                p
                for p in base.rglob("*")
                if p.is_file()
                and p.suffix.lower()
                in (".py", ".json", ".jsonl", ".md", ".txt", ".js", ".css", ".html", ".yml", ".yaml", ".toml")
            )
    for pattern in [
        "services/commerce_*.py",
        "api/commerce_*.py",
        "tests/commerce/*.py",
        "scripts/knowledge/m5_*.py",
        "scripts/smoke/commerce_*.py",
        "evaluation/commerce/*.py",
    ]:
        paths.update(p for p in root.glob(pattern) if p.is_file())
    # Reports can bind public run artifacts in the system Temp directory.
    # Preserve those bytes too before a repair; never copy arbitrary configs
    # or live SQLite databases merely because a report mentions a path.
    report = g.read(root / f"docs/implementation/{stage}/execution_report.json")
    public_extensions = {".py", ".json", ".jsonl", ".md", ".txt", ".sql", ".png", ".jpg", ".jpeg", ".webp", ".svg"}
    temp_roots = [(root / "Temp").resolve(), Path(tempfile.gettempdir()).resolve()]
    output_root = (root / "output").resolve()

    def collect_bound_outputs(value):
        if isinstance(value, dict):
            if isinstance(value.get("path"), str) and isinstance(value.get("sha256"), str):
                p = Path(value["path"])
                p = p if p.is_absolute() else root / p
                p = p.resolve()
                allowed = False
                for base in temp_roots:
                    if p.is_relative_to(base):
                        parts = p.relative_to(base).parts
                        allowed = allowed or bool(parts and parts[0].lower().startswith("m5_"))
                if p.is_relative_to(output_root):
                    parts = p.relative_to(output_root).parts
                    allowed = allowed or bool(parts and (parts[0] == "commerce" or parts[0].lower().startswith("m5_")))
                if allowed and p.is_file() and p.suffix.lower() in public_extensions:
                    paths.add(p)
            for item in value.values():
                collect_bound_outputs(item)
        elif isinstance(value, list):
            for item in value:
                collect_bound_outputs(item)

    collect_bound_outputs(report.get("artifact_index", {}))
    records = []
    for source in sorted(paths):
        data = source.read_bytes()
        digest = __import__("hashlib").sha256(data).hexdigest()
        archive = destination / "files" / digest
        archive.parent.mkdir(parents=True, exist_ok=True)
        if archive.exists():
            assert archive.read_bytes() == data
        else:
            archive.write_bytes(data)
        original_path = source.relative_to(root).as_posix() if source.is_relative_to(root) else source.as_posix()
        records.append(
            {
                "path": original_path,
                "sha256": digest,
                "bytes": len(data),
                "archive_path": archive.relative_to(root).as_posix(),
            }
        )
    assert any(r["path"] == f"docs/implementation/{stage}/execution_report.json" for r in records)
    g.write(
        destination / "manifest.json",
        {
            "record_type": "root exact public-source snapshot; not approval",
            "at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            "stage": stage,
            "label": label,
            "files": records,
        },
    )
    print(json.dumps({"snapshot": str(destination / "manifest.json"), "files": len(records)}))


if __name__ == "__main__":
    main()
