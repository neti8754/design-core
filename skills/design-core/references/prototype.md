# React prototype, simulation and approval

Read `docs/prototype-workflow.md`, `simulation/README.md`, `docs/versioning.md`. For reusable components follow [components](components.md). Use React even when the intended production platform is Android, iOS, PHP or other. The prototype is not the real application.

## Create/iterate

1. **Resolve the design before writing UI.** List the reusable roles, visible variants and states across the requested screens. Search the **pinned source** for each role, including items with no record in the work library. Run `skill_context.py --source-checkout <source> lookup "<role>" --platform react` and inspect the exact specifications. Choose a consistent source family where it fits, and record exact IDs. For each pick, use `component_build.py --source-checkout <source> plan <id> react`. Use a reusable implementation only after the plan says `reuse`. Complete and verify a missing or stale implementation through the [component route](components.md). Never substitute a local control just because an implementation is missing or the checkout cannot be read.
2. Inspect project status. If absent and the user asks for UI, initialize the project prototype:
```bash
python3 <work>/tools/prototype.py --project <project> init --name "<project name>" --design-core-commit <actual-work-commit>
```
Use actual pins, including the simulation version/commit. For an existing draft, keep the same version. For an approved prototype, never edit the tagged snapshot; open a new draft through next only when the user wants changes. Use major for a new broad alternative, minor for a batch of smaller improvements, patch for a narrow break/fix.
3. Build the requested interface in React. Render the selected verified components in the screens. Keep their project context, supported variants, styles, tokens and licenses. Vendor each verified React implementation's committed `src/` directory under `prototype/vendor/`, preserving bytes (e.g. Git archive or copy blobs from the verified commit). Preserve the approved design when composing responsive screens. Keep semantic layout, text and project-specific presentation in the project. Use existing project package tooling or create a minimal React browser development environment with a lockfile and a working dev/test script. No speculative unrelated features. Use consistent visual hierarchy, spacing, legible concise microcopy, native input/accessibility and RTL where appropriate. Keep design original and focus on the user's intended flows.
4. Integrate `SimulationProvider`, `SimulationToolbar` and project-specific mock bindings, selectors and controls. Keep the launcher small, draggable and visible even in clean mode. It opens a flexible side panel, no hard-coded roles or tabs. Default simulation off. Use only requested project data/scenarios (including arbitrary user role/permission, image, time, loading, failure, form fill etc.), indicate simulated values explicitly, support clearing/reset. Keep fake calls, permissions, files and data in mock/simulation adapters, never in reusable UI or real backend. No real side effects from simulation. Use `runMock` context for asynchronous fake operations. Clean mode uses empty/local nonmock behavior, not residual data.
5. Declare every screen/state, flow, reusable React dependency and connection in the project manifest and connections.json. For each data, action, button, permission or connection explicitly mark prototypeBehavior=mock/local/unconnected and targetBehavior=real/local/omit, real target, conditions, outcomes, states/errors, code refs and `@dc-binding <id>` markers. Buttons reference their action IDs. Simulation bindings.json is the actual source passed to createSimulation; each fake datum/action has an explicit real target or explicit omission. Review all UI elements; structural marker tests are not exhaustive. Do not conflate a local button with a real action. Make clean mode usable without connecting real services.
6. Start the actual browser preview, run tests for flows, responsive layouts, RTL, keyboard, clean and simulation modes, and fix problems. Show the user a quickly accessible working preview when available; verify it is running and do not claim a screenshot is interactive. Preserve draft changes in Git; no new version on each edit.

## Component audit

Record `prototype/component-usage.json` while implementing the design. The tool initializes an empty template. An existing draft can add the file without changing its version.

- `version` is `1`.
- `implementations` maps each exact component ID in `manifest.dependencies.components` to its vendored directory, for example `{"mcpcn/button":"prototype/vendor/button"}`. Import the verified entry with a relative module path so the audit can match it to the pinned files. A project wrapper can import and render that entry.
- `screens` maps each screen ID to its sorted component IDs. Set `codeRefs` to the actual screen modules. The audit follows local imports from the entry and checks for JSX and React element creation. Use a browser to verify that a component actually appears in the intended state, including its stylesheet, variants, keyboard behavior and RTL.
- `simulationSource` is the vendored simulation's `src/` directory if imported as local files. The exact pinned runtime is excluded from project-control checks. Use `null` when consuming the documented simulation package.
- `nativeExceptions` defaults to `[]`. When the user explicitly approves a local substitute, record its `file`, `control` (such as `button`, `role:tab` or `external:other-ui-package`), `reason` and exact `userApproval`. Include the source search or supported constraint in the rationale. Keep each exception scoped to that control and file.
- `independentExceptions` maps each independent `design-core/<slug>` used in a screen to its own `reason` and exact `userApproval`. A verified independent implementation does not inherit locked-source provenance.
- `sourceException` defaults to `null`. A prototype with no locked-source components needs a specific reason and explicit `userApproval`, in addition to documenting any native substitutes. An inaccessible source or unavailable port calls for resolving the dependency or reporting a blocker, not inventing an exception.

Run `python3 <work>/tools/prototype.py --project <project> audit-components`. The audit also runs in `checklist`, `verify` and draft approval. Validated components must match the exact vendored bytes and have a use in the entry’s local module graph. The checker detects ordinary JSX and React element factory uses, common native controls, and literal interactive ARIA roles. It cannot establish visual fidelity or runtime reachability of every conditional or computed renderer. Review those with actual browser evidence. Previously approved Git snapshots whose verification predates this policy remain readable. The next draft is subject to the new gate.

## Review and explicit approval

```bash
python3 <work>/tools/prototype.py --project <project> checklist
python3 <work>/tools/prototype.py --project <project> verify --coverage <actual-coverage-file> --test-command <actual-argv>
python3 <work>/tools/prototype.py --project <project> check
```

Use actual test results and per-case evidence. Save all required code, dependency pins, fixtures, manifests, tests and receipts in the project, not in Design Core. Ask the user to inspect the preview and approve only when they are satisfied. If they request changes, continue the same draft. If they explicitly approve the current version, commit all relevant work, ensure checkout clean, then run:

```bash
python3 <work>/tools/prototype.py --project <project> approve --confirmation "<actual user's approval>"
```

Verify the annotated tag and exact commit; publish project commit/tag to authorized GitHub repo. Do not invent or infer approval from successful tests or from "continue building". Do not proceed to target implementation merely because the prototype was approved.

## Follow-up versions and restoration

```bash
python3 <work>/tools/prototype.py --project <project> next minor
python3 <work>/tools/prototype.py --project <project> next patch
python3 <work>/tools/prototype.py --project <project> next major --from-version <approved-version> --worktree <new-alternative-path>
python3 <work>/tools/prototype.py --project <project> list
python3 <work>/tools/prototype.py --project <project> inspect <version>
python3 <work>/tools/prototype.py --project <project> restore <version> --worktree <new-path>
```

Choose one action, not the entire sequence. Preserve approved versions in Git and keep alternatives separate; no reset or overwrite. Approved version selection for target is separate from creating a new prototype.
