# Lessons

[简体中文](LESSONS.md) · **English**

Record evidence and regression tests for repeated failures. Automate checks where possible. An entry does not mean a fix has shipped.

| Symptom | Review |
| --- | --- |
| Neighboring methods break a patch. | Add separate accessors and require unique matches in the target function. Report source checks separately from builds. [Tests](codex-suggest/tests/test_adapter.py) |
| Older processes do not record usage. | Test restart and resume. Keep missing measurements distinct from zero. [Stats](codex-suggest/tests/test_stats.py) |
| Resumed history can dilute the share. | Check the time window for both totals and document gaps. [Shares](codex-suggest/tests/test_shares.py) |
| A default identity can affect other repositories. | Test matching and unrelated remotes and verify recovery. [Git](git-identity/tests/test_identity.py) |
| A successful no-op release does not prove PR access. | Verify the release PR and tag. [Release guide](RELEASING.en.md) |

```sh
python3 -B codex-suggest/tests/test_stats.py
python3 -B codex-suggest/tests/test_shares.py
python3 -B git-identity/tests/test_identity.py
```
