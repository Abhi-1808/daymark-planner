# Final QC pass — research documentation

A focused quality-control pass before integrating the research documentation
branch. It does not add new research; it reconciles, validates and corrects.

Branch: `docs/research-foundations` · integration base: `origin/main`
(merge-base `d0ede5d`).

---

## 1. Bibliography reconciliation

Full table: [`historical-research/bibliography-reconciliation.md`](historical-research/bibliography-reconciliation.md).

- 45 original entries across the three source documents (R01 18, R02 14,
  R04 13) → **38 unique works** after 7 duplicates.
- **Duplicates:** Local-First PDF = Local-First (R01 #1/#2); Truto, Nango,
  Gamified Habit Formation, Guidance for Blacksmiths appear in both R01 and
  R02; Habitica appears in two roles.
- **Exclusions:** none for quality; every original source is represented.
- **Corrections made in this pass:**
  - Fixed a mis-titled AISHE reference (an earlier draft wrongly titled it).
  - Added 3 sources that were missing: Guidance for Blacksmiths (Habitica),
    Tool Finder planner comparison, Bennett 2026CSAE100 instructions.
- **Unverified/secondary flagged:** B2–B5, G3, H2, C4, C5, P1–P11, P13.
- **Verified this pass (DOI/registry):** A1, C1, C2, C3, C6, D1, D2, L1, B1,
  G1, G2, H1, E1, S2, S3.
- No references were added merely to raise the count (only 4 normative
  standards + internal project docs beyond the originals).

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

## Summary of corrections applied

| Area                | Correction                                                                                   |
| ------------------- | -------------------------------------------------------------------------------------------- |
| Bibliography        | replaced a mis-titled AISHE entry; added 3 missing sources                                   |
| CITATION.cff        | `license` → `license-url`; version `0.1.0` → `1.0.0`; date updated; validated against schema |
| Literature docs     | added missing contrasting/limitations/alternatives sections to 5 of 6                        |
| Traceability matrix | corrected 5 fabricated test names; corrected backup/restore status; fixed typo               |

No code changed; no push; commits on `docs/research-foundations` only.
