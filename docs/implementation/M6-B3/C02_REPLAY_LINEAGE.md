# C02 offline replay baselines

The canonical bridge under `c02_bridge_fixture/` is historical evidence. Its synthetic index grant adds bridge fields to the old grant format. The dormant product route rejects those fields in the legacy loader. Use the original baseline to reproduce the bridge and the current source to exercise the separately typed routes.

## Historical bridge

From the repository root, choose a new sibling directory for a detached checkout at `69142a71b01e8960004d90986f197555bedc31cf`. The four bridge files in that commit contain the original access and fixture constraints.

```powershell
git worktree add --detach ../commerce-c02-history 69142a71b01e8960004d90986f197555bedc31cf
Push-Location ../commerce-c02-history
try {
    New-Item -ItemType Directory -Path Temp/C02-stage3-final | Out-Null
    Copy-Item -LiteralPath docs/implementation/M6-B3/c02_bridge_fixture/README.md,docs/implementation/M6-B3/c02_bridge_fixture/bridge.py,docs/implementation/M6-B3/c02_bridge_fixture/decision-request.md,docs/implementation/M6-B3/c02_bridge_fixture/test_integration.py -Destination Temp/C02-stage3-final
    python -I -B -X utf8 Temp/C02-stage3-final/test_integration.py
} finally {
    Pop-Location
}
```

The clean checkout lacks the external historical unsigned-envelope evidence. The suite explicitly skips that one check when the file is absent.

## Dormant product contract

From the repository root, create a new disposable parent with the checkout under `source/` and test outputs beside it. The three suites use Python 3.12 and synthetic transports.

```powershell
$kit = New-Item -ItemType Directory -Path ../commerce-c02-current
git worktree add --detach (Join-Path $kit.FullName 'source') HEAD
New-Item -ItemType Directory -Path (Join-Path $kit.FullName 'evidence') | Out-Null
Push-Location $kit.FullName
try {
    $tests = 'source/docs/implementation/M6-B3/candidate_source_r5/tests'
    foreach ($suite in 'contract', 'dispatch', 'product_proof') {
        python -I -B -X utf8 "$tests/test_m6_c02_$suite.py"
        if ($LASTEXITCODE -ne 0) { throw "C02 suite $suite failed with exit $LASTEXITCODE" }
    }
} finally {
    Pop-Location
}
```

They exercise typed routing, refusal boundaries, the 42,687-key synthetic snapshot, and inert release comparison. Operational use, current-plan seed ownership, and real recovery require separate evidence.
