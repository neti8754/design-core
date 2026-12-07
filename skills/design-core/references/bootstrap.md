# Locate and verify the Design Core environment

Use separate checkouts within a writable cloud/workspace environment. Prefer the actual GitHub connection or existing checkout; do not require a local personal computer. The only work repository is `neti8754/design-core` and the only source repository is `neti8754/design-core-sources`. The user project must be identified independently. An explicit repo URL or selected current project is sufficient; don't ask for confirmation of obvious routine paths.

1. Locate the work repo (e.g. `DESIGN_CORE_HOME`, `~/.codex/design-core/work`, or a sibling checkout). For source lookup, also check `~/.codex/design-core/source` if present. When running from the repository skill, the repo root is two levels above the skill directory. Inspect its system.json and exact Git HEAD. If absent, use the authorized GitHub connection or authenticated Git to clone the correct private repo. Never hard-code an access token or print remote credentials. Use a writable work branch with architectureVersion 1.0.0. Keep release snapshots and approved tags immutable; do not switch architecture generations without an explicit upgrade. Use the compatible work revision that supplies the tools required by the installed skill. Check that `prototype.py --help` lists `audit-components` before using the prototype route. An older architecture-compatible checkout can lack that gate. Select the work revision containing it and record its exact commit. Keep release tags and the locked source pin intact.
2. Locate or obtain a separate read-only Git source checkout containing the pinned commit from work/system.json. Do not checkout a mutable source branch as authority. Git operations are read-only for this repo; the tooling reads commit:path. Save any temporary pinned index outside the project/work repository. If cloning or materializing from the connected service fails, don't synthesize original code or hashes.
3. Use the project checkout selected by the user. Inspect Git status and preserve existing changes. For new projects initialize Git when requested, use the user's repo permissions, and do not publish without authorization. Synchronize applicable tags/branches before version allocation; don't reset or force-update a conflicting checkout.
4. For prototype work or validating an approved prototype during target handoff, install the pinned parser with `npm ci --prefix <work>/tools/prototype-ui-audit` if it is not installed. Run read-only checks:

```bash
python3 <work>/tools/skill_context.py --source-checkout <source> doctor
python3 <work>/tools/skill_context.py status --project <project>
```

For a status-only request, omit source checkout if not needed. A false workCheckout means no valid work Git root; obtain a real checkout before persisting work. A sourceCheckoutVerified false means the original cannot be used until verified. The doctor reports capability, not a test certification. Python 3.12+ and Git are needed for the tools (Git archives and path safety); Node/npm or target-native tools are needed for the respective actual build. Install scoped missing dependencies if authorized and available.

Commands below use placeholders, not literal shell arguments. Paths can contain spaces; quote them. Run `--help` on the actual tool when uncertain. Never hard-code live project/version names from examples. Prefer narrow index lookups and only read the relevant source specification, correction plan and reference. No need to load all 104 original specs.

For work-index commands that require the original index:

```bash
git -C <source> show e097b8b0b90ee882c86e51b5239434ce112008dc:index.json > <temporary-source-index>
python3 <work>/tools/work_index.py --source-index <temporary-source-index> check
```

Use the exact system pin, never HEAD. If the work/source connection is unavailable, read-only inspection via the connector may help; actual Git snapshot gates require Git data. Do not claim equivalent verification on unsupported data.

When writing, commit only the specific intended changes in the appropriate repository. Check current remote head before publishing and confirm the resulting commit/ref. Resolve ordinary non-fast-forward changes without overwriting others; never force. Preserve release/approval tags and the separation of source, work library and project.
