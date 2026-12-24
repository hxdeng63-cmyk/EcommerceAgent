# C08 synthetic inspection replay

This fixture demonstrates exact byte and record checks with invented actors, versions, source assets, and inert grant-shaped records. The candidate and final-shaped fixtures both return `inactive`. A refusal carries a bounded reason and no inspected identities or input values.

Use an independently obtained SHA-256 pin and a trusted verifier from the review evidence. The verifier must check the exact five-file layout, allowlist bytes and each member before executing the runner. In a clean directory holding the `public/` tree and the separately reviewed verifier at `verification/verify_public.py`, run:

```powershell
python -I -B -S -X utf8 verification/verify_public.py --sha256 <independent-review-pin>
```

Use Python 3.12 and an offline checkout with a short path on Windows. The runner creates disposable synthetic files and reports test counts, read-only inspector audit and exact module origins. The demonstration's scope is its generated fixture behavior. Project history, registry protection, runtime selection and operating authority need separate evidence.
