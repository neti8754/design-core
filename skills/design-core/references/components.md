# Reusable components

Read the relevant work docs first: `docs/work-index.md`, `docs/corrections.md`, `docs/component-build.md`; read `docs/versioning.md` for a version transition.

## Find and classify

```bash
python3 <work>/tools/skill_context.py --source-checkout <source> lookup "button" --platform react
python3 <work>/tools/component_build.py --source-checkout <source> plan <exact-id> <platform>
```

Choose by semantics, source namespace and states, not visual name alone. If the lookup returns a source-derived component missing a work record, plan can build directly from the original. If lookup cannot check the source, don't conclude that an original is absent. For no suitable original, register `design-core/<slug>`, source=null and a precise shared contract; never mark a custom component as OpenAI. Avoid copying a specific existing proprietary product interface; use reusable licensed components in original compositions.

- General design or behavior: update shared contract and append general correction.
- Target-specific technical/functional issue: append only to its platform journal. Explicitly justify any design deviation.
- Project-specific copy/layout/business workflow/mock: keep it in the project. Do not contaminate the reusable library.
- A change request must be captured, not silently ignored because a component is currently reuse. Use `plan ... --force` when a new requirement demands rebuild.

## Build/rebuild

1. Inspect plan. Reuse only if decision=reuse and required behavior matches. Otherwise read the original code via exact commit, source specification and dependencies, all applicable general and target corrections and the work contract. Use `corrections.py history <id>` and `plan <id> --platform <platform>` for journal records. Don't port React-local technical fixes to another target.
2. For a correction, prepare a JSON event according to docs/corrections.md (problem, expected, solution, checks, failed attempts, scope, reason). Update/replace/revoke append-only with the next sequence; never delete historical fixes. Record only reusable agreed requirements. If no component folder yet, register the actual contract and metadata before appending. Read the resulting active plan.
3. Implement the complete component. If the common contract changes, update it and its version/receipt; inspect affected platform statuses. Build using target-native primitives, not a foreign UI runtime. Resolve dependencies from the pinned source; preserve applicable licenses, accessibility, RTL, dark/light, meaningful states and variants. For missing technical capability, document and test a justified equivalent; do not mark fake coverage.
4. Set candidate metadata draft, correct origin, contract revision and implementation version. Use the version policy; don't increment on every edit. Run plan again after actual changes. Generate tests and real evidence for **each** coverage case, including literal values, meaningful combinations and every retained correction. Required cases cannot be dropped for convenience. Use the source exception mechanism only with genuine documented applicable correction or nonapplicability evidence.
5. Run actual verification:

```bash
python3 <work>/tools/component_build.py --source-checkout <source> verify <id> <platform> --coverage <coverage-file> --test-command <actual-argv>
python3 <work>/tools/work_index.py --source-index <pinned-index> build
python3 <work>/tools/work_index.py --source-index <pinned-index> check
python3 <work>/tools/component_build.py --source-checkout <source> plan <id> <platform>
```

Use real test output and evidence paths, never fabricate passes. On failure fix the issue, retain useful failed-attempt notes, rerun. Do not publish a reusable implementation until plan returns reuse. Other platforms affected by a general correction may remain stale until required; never silently mark them validated, and don't rebuild all platforms without need. Save actual reusable work, tests, notes, receipts and index in the same commit. No source change. When consuming from a project, record the actual successful work commit, source commit, contract/version, implementation/version and active correction receipt; preserve pins and licensing.
