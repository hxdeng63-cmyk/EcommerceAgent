# C07 replay results

The isolated C07 engineering candidate passed the 40 frozen analysis-entry tests, the 8 frozen clarification-flow tests and 16 focused tests. Two separate interpreter processes verified that the original `abc_product` clarification survives a bare-month answer and a restart in both direct and mixed conversations. Each resumed conversation called `abc_product` exactly once with the original `start` and the supplied `as_of`.

The focused tests reproduced the previous candidate failures before the repair. Date-only follow-ups now retain each of the eight tools and preserve the exact typed parameters, including the nullable RFM lookback and decimal anomaly threshold. A named analysis request followed by `并解释一下口径` without a comma takes the mixed route. Standalone knowledge questions stay on the knowledge route. The queued-to-running cancellation interleaving records one cancellation event, prevents the worker from reaching the tool, and publishes no result.

When anomaly scan asks for `target_month`, a complete month such as `2018-06` or `2018年6月` supplies that parameter in direct and mixed turns. A month with no year remains pending. When the outstanding field is `as_of`, the session keeps the original tool and waits for a complete date.

Run from the checkout root with the Python 3.12 CommerceAgent environment.

```powershell
python -I -B -X utf8 docs/implementation/C07/replay.py --evidence-dir C07-local-replay
```

The replay verifies and assembles the candidate into the new evidence directory. It writes exact commands, exit codes and log hashes to `processes.json` in that directory. The previous independent review requested repairs. This revision awaits independent review.

Candidate `source_manifest.json` SHA-256 `35158cee630335a29473412e5f9032eea48373335dd8133cf67bf92d14ead3bb`.

This replay used synthetic fixtures and did not contact external services. The results cover engineering tests. Business 48, real M7, versioned authorization, and integration remain separate milestones.
