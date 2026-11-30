# ADR-0047: Editing the configuration from the console

- **Status:** Proposed
- **Date:** 2026-11-29

## Context

The console ([ADR-0046](0046-a-local-web-console.md)) shows the configuration read-only (U5); its Config page left editing "for later, with its own ADR". On 2026-11-29, walking through the console, Pablo asked to change from the page what a backtest experiment changes, instead of editing TOML files by hand. Questions answered with him the same day:

- **What:** risk profiles, strategy parameters, budgets, and the backtests' starting cash. **Create** new risk profiles and new strategies; **no delete**.
- **How a file is written:** a form changes only the values it shows, and every comment and blank line in the file is kept.
- **Undo:** the previous version of a file is kept before each save.
- **Paper:** the workspace's configuration is also what `tyche paper run` trades with. Once paper trading has started, a save warns of that and needs a confirmation.

Tyche's rules a writer must keep:

- **Never weaken a guardrail** (CLAUDE.md rules 2 and 3, [ADR-0032](0032-risk-limits-in-three-layers.md)). The guardrails are the ceiling every profile is checked against.
- **Never move `holdout_starts` later** (CLAUDE.md rule 9, [ADR-0024](0024-backtest-runner-holdout-and-run-record.md)).
- **Vendor libraries only under `tyche.adapters`**; `tomllib` (standard library) reads TOML but cannot write it.

Library facts, read from PyPI on 2026-11-29: tomlkit 0.15.3, MIT, Python 3.9 or later, "style preserving TOML library": it parses a file into a document that keeps comments, whitespace and key order, and writes it back unchanged except for the values set.

## Decision

1. **Editable, and nothing else.** From the page: a risk profile's five limits (`config/risk/<name>.toml`), a strategy's parameters (`config/strategies/<name>.toml`), the budgets (`[strategies]` in `config/tyche.toml`) and `[backtest] starting_cash`. Create: a risk profile (a copy of an existing one, renamed and adjusted) and a strategy (a plugin, a name, its parameters). **Never editable:** the guardrails, `holdout_starts`, the market profile, the costs, the sweeps, `.env`. No delete: removing a file stays a manual act.

2. **Checked before it is written.** A save applies the change to a copy of `config/` in a temporary folder, then loads it as `tyche config check --risk-profile <the affected profile>` does: the configuration, every profile against the guardrails, every strategy built. Only if that passes is the real file written; otherwise nothing changes and the page shows the check's message. A change cannot leave the workspace in a state its own check refuses.

3. **Only the values touched, comments kept.** Files are rewritten with tomlkit, in a new adapter (`tyche.adapters.config_files`); an import contract keeps tomlkit there. Decimals stay strings, as the loader requires.

4. **A backup before every save.** The file as it was is copied to `config/.history/<UTC time>-<folder>-<file>` before the new one replaces it. A new file has nothing to back up. The new file is written to a temporary name and renamed over the old, so a crash leaves one or the other, never half a file. Restoring is copying a backup back, by hand.

5. **Paper trading is warned about, then allowed.** Once a paper checkpoint exists, a save is refused unless the request confirms it knows the next paper run trades with the change; the page asks first. Experiments belong in a sandbox workspace (`tyche init --home ~/tyche-sandbox`).

6. **One thing at a time.** A save is refused while a command started from the console is running, as a second run is (ADR-0046).

7. **Recorded.** Each save is logged (what file, which keys, the backup's name, the new config hash). Every run records its configuration and hash already, so any result remains reproducible whatever is edited later.

8. **In three PRs:** E1, this ADR, the saving machinery and risk profiles (edit and create); E2, strategies (edit parameters, create from a plugin, the form built from each plugin's parameter model); E3, budgets and starting cash.

## Alternatives considered

- **Rewrite the file from the form**, no new library: the explanatory comments the template ships would be lost on the first save.
- **A raw text editor in the page**, checked before saving: the most flexible, and the easiest place for a typo; a form also makes "never the guardrails" a matter of which fields exist.
- **A git commit per save:** needs the workspace to be a git repository, which is recommended but not required; a backup folder works either way.
- **Locking strategies and budgets while paper trading:** safer for the paper account, but Pablo prefers a warning; the sandbox workspace is the recommended place to experiment.

## Consequences

- A new runtime dependency, `tomlkit` 0.15.3 (MIT).
- The console can now write to the workspace's `config/`, through four kinds of request only, each checked like the CLI's check. The guardrails and the holdout remain file-only, and CLAUDE.md's rules for agents are unchanged: agents never edit guardrails or a live risk profile, and never call the console.
- `config/.history/` grows by one small file per save; nothing prunes it.
- Edits made in the real workspace change what later backtests and paper runs do; the run records say which configuration each used.
