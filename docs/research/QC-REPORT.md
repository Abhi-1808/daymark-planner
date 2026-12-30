# Final QC pass — research documentation

A focused quality-control pass before integrating the research documentation
branch. It does not add new research; it reconciles, validates and corrects.

Branch: `docs/research-foundations` · integration base: `origin/main`
(merge-base `d0ede5d`).

---

## 1. Bibliography reconciliation

Full table: [`historical-research/bibliography-reconciliation.md`](historical-research/bibliography-reconciliation.md).
Counts are derived from the machine-readable
[`historical-research/source-register.json`](historical-research/source-register.json)
by [`build-source-register.py`](historical-research/build-source-register.py).

- **45** original reference rows across the three source documents
  (R01 18, R02 14, R04 13).
- **5** explicitly documented duplicates (R01 #2; R02 #2, #3, #4, #9).
- **40** non-duplicate rows map to **41** distinct annotated ids (R01 #17 maps
  to G4/P8).
- **11** annotated ids have no historical mapping (sources introduced beyond
  the three documents: B1, G1, G2, C6, S1, S2, S3, I1, I2, I3, I5).
- **52** annotated entries = 41 mapped + 11 introduced; **21** BibTeX entries
  (a curated subset).
- **Corrections made:** fixed a mis-titled AISHE reference; added three sources
  that were missing (Guidance for Blacksmiths, Tool Finder, Bennett 2026CSAE100);
  replaced an earlier incorrect "38 unique / 7 duplicates" count and a
  "38 + 4 + 5 + 5 = 52" decomposition that the table did not support.
- **Unverified/secondary flagged:** B2–B5, G3, H2, C4, C5, P1–P11, P13.
- **Verified this pass (DOI/registry):** A1, C1, C2, C3, C6, D1, D2, L1, B1,
  G1, G2, H1, E1, S2, S3.

## 2. CITATION.cff schema validation

Validated with `cffconvert --validate` against the **CFF 1.2.0 JSON schema**
(not just YAML):

- **Result: valid** (`CITATION.cff is valid`, schema 1.2.0).
- **Corrections made:** `license: LicenseRef-Proprietary` was rejected by the
  schema (no SPDX escape for all-rights-reserved). Replaced with
  `license-url` → `COPYRIGHT.md` (the CFF field for non-SPDX licenses).
- **Metadata verified:** `version: 1.0.0` matches `frontend/package.json` and
  `mobile/pubspec.yaml` (was incorrectly `0.1.0`); `date-released: 2026-12-30`
  matches the latest commit date; no git tag exists, so this is the branch
  date.
- **Attribution:** author `Arya, Abhishek Kumar` (Bennett University) matches
  the Milestone 2 report; `COPYRIGHT.md` reserves rights.

## 3. Changed-file summary and branch comparison

**Integration base:** `origin/main` at the PR #5 merge; merge-base `d0ede5d`.

**Five local commits** (all on `docs/research-foundations`):

| Commit    | Subject                                                                | Assignment phase                | Related?           |
| --------- | ---------------------------------------------------------------------- | ------------------------------- | ------------------ |
| `4855a37` | Align markdown table separators in research docs                       | formatting of existing audits   | related (cosmetic) |
| `0333230` | Add revised recovery roadmap                                           | roadmap (research direction)    | related            |
| `80c8588` | Add design research and bibliography docs                              | document the two reading briefs | related            |
| `f50603d` | Research hub: methodology, inventory, bibliography, traceability       | Phases 1, 2, 4, 8               | related            |
| `c48dd54` | Literature reviews, engineering research, evaluation, product research | Phases 3, 5, 6, 7               | related            |

**Files changed vs `origin/main`:** 28 paths — **all documentation**
(`docs/**`, `README.md`, `CITATION.cff`). **No application code changed**
(verified: zero non-doc paths).

**Unrelated changes:** none. The only "unrelated" item is the cosmetic
table-alignment of six existing audit docs (`4855a37`); it touches no content.

**Note on the merge-base:** `80c8588` (design research + bibliography) was
drafted against the earlier `docs/readme-for-everyone` lineage before this
branch, so the diff vs `origin/main` includes it; it is relevant to the
research assignment.

## 4. Literature review quality

All six literature documents were brought to the same required structure:
research problem · findings · **contrasting approaches** · **limitations of
the evidence** · **alternative approaches considered** · relevance · existing
implementation · open questions.

| Document              | Had synthesis gap                        | Fixed |
| --------------------- | ---------------------------------------- | ----- |
| scheduling-algorithms | complete                                 | —     |
| learning-science      | lacked "alternative approaches"          | added |
| distributed-systems   | lacked contrast/limitations/alternatives | added |
| calendar-protocols    | lacked contrast/limitations/alternatives | added |
| behavioral-science    | lacked contrast/alternatives             | added |
| accessibility-and-hci | lacked contrast/limitations/alternatives | added |

Each doc now has genuine synthesis: a comparison table, an explicit evidence
limitation, and why an approach was adopted/rejected/deferred.

## 5. Traceability matrix verified against source

Every "implemented" row now cites a real `file::symbol`, and every "verified"
row cites a real test function or experiment.

**Findings from verification:**

- 5 invented/incorrect test names in the first draft were corrected to the
  actual test functions in the codebase (all verified FOUND).
- **Backup/restore was mis-marked "Implemented and verified".** It is
  implemented (`backend/backup.py`, `store.backup`/`restore_backup`,
  `main.py:/api/backup.json`) but **lacks identified dedicated test coverage**
  (grep of `tests/` found 0 references; a full coverage review was not
  performed). Corrected to **"Implemented; lacks identified dedicated test
  coverage"**.
- A typo (`bubble smoke`) fixed to `browser_smoke.py::protected_revocation`.
- All commit hashes in the matrix verified with `git cat-file`.

## 6. Follow-up corrections (review of commit `13e31cd`)

An independent review rejected the "38 + 4 + 5 + 5 = 52" reconciliation
because it did not match the table. Corrections made, all derived from
tooling rather than assertion:

- **Machine-readable source register:**
  `historical-research/source-register.json` (per-source canonical id,
  evidence class, verification status, historical locations, annotated ids,
  BibTeX keys, duplicate rows), built by
  `historical-research/build-source-register.py`. The annotated-id → BibTeX-key
  mapping is an explicit data file (`bibtex-mapping.json`), not hidden in code.
- **Counts recomputed from the register:** 45 historical rows, 5 duplicates,
  40 non-duplicate rows → 41 distinct mapped annotated ids, 11 introduced
  sources, 52 annotated, 22 BibTeX (21 + RFC 9700). The incorrect
  "38 unique / 7 duplicates" figure is removed. All statistics are emitted by
  the builder into [`register-stats.md`](historical-research/register-stats.md).
- **Sources introduced beyond the historical documents** are listed explicitly
  (B1, G1, G2, C6, S1, S2, S3, I1, I2, I3, I5).
- **Evidence classes** are now one of: peer-reviewed, textbook, standard,
  official-docs, government, product-docs, industry, internal; the breakdown
  sums to the 52 annotated entries (see `register-stats.md`).
- **Verified peer-reviewed entries: 5** (Dunlosky, Shapiro, Ryan & Deci,
  Lally, Sailer) — corrected from an earlier miscount of 6.
- **Validation:** the builder now checks duplicate annotated ids, missing
  BibTeX keys, unknown annotated ids in historical mappings, duplicate rows
  without a prior row, missing evidence classes and unmapped BibTeX keys
  (`validation.issue_count` in the register; 0 issues at present).
- **Scope:** the tool is *annotated-reference reconciliation*, not
  canonical-source deduplication (G4/P8 share one work and are not merged).
- **Local-only, not local-first:** CITATION.cff, architecture.md, the matrix
  and the distributed-systems review now say local-only (no cross-device
  sync/merge); Kleppmann is cited as the conceptual reference only.
- **WCAG:** criterion references corrected — Target Size (Minimum) is 2.5.8
  (2.4.11 is Focus Not Obscured).
- **CSV / backup:** CSV escape symbol is `transfer.py::needs_apostrophe_escape`
  (not models.py); backup is a logical workspace backup (JSON), not SQLite's
  Online Backup API.
- **Android status** corrected against CI: the "Daymark checks" run on
  `13e31cd` passed, including the android job whose log shows the debug APK
  built (`✓ Built …/app-debug.apk`); NDK/APK CI blocker resolved, physical
  device testing still outstanding.
- **Accessibility claims** corrected: `:focus-visible` and
  `prefers-reduced-motion` exist in source; the browser smoke does not run a
  keyboard-navigation journey or contrast check, so those are now listed as
  not tested (previously overstated).
- **Roadmap Phase 00 state** refreshed to the current `origin/main` (`3ebf5fd`).

## Summary of corrections applied

| Area                | Correction                                                                                   |
| ------------------- | -------------------------------------------------------------------------------------------- |
| Bibliography        | register-based counts; fixed AISHE title; added 3 missing sources; removed wrong 38/7 counts |
| CITATION.cff        | `license` → `license-url`; version `0.1.0` → `1.0.0`; removed a commit-as-release date; CFF 1.2.0 valid |
| Literature docs     | contrasting/limitations/alternatives sections; corrected accessibility claims               |
| Traceability matrix | real test names; backup/restore coverage wording; Android CI-verified row                    |
| Engineering doc     | Android CI verified against the CI run log                                                   |
| Roadmap             | Phase 00 branch state refreshed                                                              |

No application code changed. Branch `docs/research-foundations` against
`origin/main` (`3ebf5fd`); the draft PR is #8.
