# C.3 — Experimental corpus and expected contents
Date: 2026-12-03. DALI-027–028. Base c9611fc. Owner authorized implementation and requested minimal owner manual testing; clinical UAT delegated to Nisha.

## Implementation
- 27 cases, 11 families, C08/C10 deferred. C11 promoted to required. Each case uses standard attachment configuration, even no-op controls. C02 dynamically calls the existing mislabel helper with the explicitly chosen ibuprofen ingredient. No automatic match calibration for registered scenarios.
- C06.05 malformed identifier tests syntax, not a retired/unassigned numeric code. C06.03 means absent from label, not necessarily unidentifiable from chart. C06.08 removes event-specific reaction details, independent reaction, and associated outcome; allergy label/status remain. C06.10 and C06.14 remove both structured copies. C06.04 preserves text since renderer does not show coding system.
- New R01-uncertainty-matched profile changes reaction knowledge only, with neutral uncertainty wording and existing source retained. Historical R01-unknown remains unchanged. C07 changes only verification.
- Independent JSON contracts specify membership counts, selected values, omissions, chronology, references, text and unchanged tables. Expectations are authored, not generated from actual results. Bounded verifier distinguishes absent/null/empty and fails on wrong cardinality. Not a clinical assessment engine or exhaustive independent oracle for every field.
- Runner reuses source generation/persistence/attachment/package APIs. Verifies before persistence and again after storage; exports research and clinical-only ZIPs and independently hashed sidecar reports. No package schema change. Existing revision-dependent raw snapshot identity retained. Export timestamps and archive hashes may vary. Fresh output directories required; repeated DB import remains idempotent. Run-all stops at first failure and may leave partial evidence; summary only on success.
- Workbench registered scenario loader scoped to exact v3 assertion profile; explicit load, strict preview, existing apply/compare. Manual edit creates custom draft or fails strict verification if same case ID retained. No new workspace, dependencies or migration.
- CI executes full corpus, validates both package variants and retains artifacts. Test suite includes all cases, negative verifier tests, strict preview, matched uncertainty, repeat persistence, restore and UI smoke. Runtime acceptance pending.
- Research artifact names, fixture demographics and directory labels still reveal scenario identity. Clinical-only ZIP excludes research content but is not a blinded delivery artifact. Neutralize before blinded handoff.
- Deferred C.4: clearer incompatible importer error, uncertainty punctuation, integrated integrity review; no retroactive mutation of accepted v3 content. No FHIR, PIQI, CQL, negative evaluation or relabeling.

## Owner smoke
```bash
git switch --track origin/clinical/c3-experimental-corpus
python -m documentation.scenarios run-all --db /tmp/dali-c3.duckdb --out /tmp/dali-c3-evidence
```
Expected summary 27 cases, all passed. Open existing workbench on DB and inspect one case if desired. No repeated manual mechanics walkthrough. Separate clinical UAT: [NISHA-UAT.md](NISHA-UAT.md). Automated success is technical acceptance, not clinical correctness.
