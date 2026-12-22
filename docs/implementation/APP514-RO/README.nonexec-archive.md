# APP514-RO historical evidence archive

The two `.py.archive` members preserve failed historical scripts byte for byte.
[The manifest](non_exec_archive_manifest.json) maps each original path to its
archive and records the baseline Git commit, blob, byte count and SHA-256.

[The reference inventory](non_exec_archive_reference_disposition.json) records
the frozen tree snapshots and adoption records that name the original paths.
Read those records in their historical Git checkout when verifying the old
layout. Use the archive mapping to inspect the equivalent bytes in this tree.

To check an archive, compare its SHA-256 and byte count with the manifest. To
recover an original path for historical inspection, open a separate checkout
at the listed baseline commit. Keep the archive members as evidence files.
