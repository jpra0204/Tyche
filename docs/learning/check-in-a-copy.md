# Check in a copy, then swap

**The pattern:** before changing something that must always be valid, make the change in a copy, check the copy the same way the real thing is checked, and only then replace the real thing in one step. Keep what it was.

## Why it matters here

Tyche refuses to run on a configuration that fails its check. If the console wrote a risk profile straight into `config/risk/` and the result broke a guardrail, every backtest and the next paper run would refuse to start, and you would be fixing a file by hand. So a save from the console ([ADR-0047](../adr/0047-editing-the-config-from-the-console.md)) does three things, in this order:

1. **Change only what you touched.** The file is edited, not rewritten: its comments stay (tomlkit).
2. **Check a copy.** `config/` is copied to a temporary folder, the changed file is put there, and the copy is loaded exactly as `tyche config check --risk-profile <name>` loads it. If the check refuses, nothing real was touched, and you see the check's own message.
3. **Swap, keeping the old.** The file as it was goes to `config/.history/`; the new one is written under a temporary name and renamed over the old, so the file is always whole: old or new, never half.

The same idea appears elsewhere: a database transaction (prepare, then commit), a deploy that builds a new version beside the old before switching traffic, the kill switch's flag file written then renamed.

## In Tyche

- `tyche.adapters.config_files`: `set_values` (edit, keep comments) and `replace_with_backup` (keep the old, rename the new in).
- `tyche.runtime.config_edit`: `_checked` (the copy and its check) and `save_risk_profile`.
- The console's Config page, **Risk** tab: **Edit** and **New profile**.

## What it costs

- A copy of `config/` per save: a few kilobytes, a few milliseconds.
- One small file in `config/.history/` per save, never pruned.
- The check is only as good as `tyche config check`: it proves the configuration loads and fits the guardrails, not that the limits are wise.
