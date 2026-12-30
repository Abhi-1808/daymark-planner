"""Build the machine-readable source register for Daymark's research docs.

Reads (all under docs/research/):
  BIBLIOGRAPHY.md                                 annotated entries
  references.bib                                  BibTeX keys
  historical-research/bibliography-reconciliation.md   historical rows -> bib IDs

Writes:
  historical-research/source-register.json

The register has one record per canonical source:
  canonical_id        stable id (the annotated id, e.g. "D1", "L1")
  title / metadata    from the annotated source row
  evidence_class      peer-reviewed | standard | official-docs | product-docs |
                      industry | internal
  verification        verified | unverified | product-docs
  historical_locations  [{document, entry_no}] or [] if introduced later
  annotated_ids       [id] (usually one; G4/P8 share a work)
  bibtex_keys         [key] or []
  duplicate_rows      historical rows that duplicate this source

Counts are computed here and printed. Run from the repository root:
  python docs/research/historical-research/build-source-register.py
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RES = ROOT / "docs" / "research"
HIST = RES / "historical-research"


def parse_bibliography():
    """Parse BIBLIOGRAPHY.md tables -> annotated entries (3- or 4-column)."""
    text = (RES / "BIBLIOGRAPHY.md").read_text(encoding="utf-8")
    entries = []
    for line in text.splitlines():
        if not re.match(r"^\|\s*[A-Z]\d+\s*\|", line):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        bid = cells[0]
        source = cells[1].replace("**", "").strip()
        if len(cells) >= 4:
            cls, rel = cells[2].strip(), cells[3].strip()
        elif len(cells) == 3:
            cls, rel = cells[2].strip(), ""
        else:
            continue
        entries.append({"annotated_id": bid, "source": source,
                        "evidence_class": cls, "relevance": rel})
    return entries


def parse_bib_keys():
    text = (RES / "references.bib").read_text(encoding="utf-8")
    return [m.group(1).strip() for m in re.finditer(r"@\w+\{([^,]+),", text)]


def parse_reconciliation():
    """Parse the three reconciliation tables -> historical rows."""
    text = (HIST / "bibliography-reconciliation.md").read_text(encoding="utf-8")
    rows = []
    section = None
    for line in text.splitlines():
        if line.startswith("### R01"):
            section = "R01"
        elif line.startswith("### R02"):
            section = "R02"
        elif line.startswith("### R04"):
            section = "R04"
        if not re.match(r"^\|\s*\d+\s*\|", line):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 4:
            continue
        num, orig, bid, status = cells[0], cells[1], cells[2], cells[3]
        ids = [x.strip() for x in re.split(r"\s*/\s*", bid) if x.strip()]
        rows.append({"document": section, "entry_no": num,
                     "original_entry": orig, "bib_ids": ids, "status": status})
    return rows


def classify_evidence(raw_class):
    c = raw_class.lower()
    if "peer" in c:
        return "peer-reviewed"
    if "textbook" in c:
        return "textbook"
    if "standard" in c:
        return "standard"
    if "official" in c:
        return "official-docs"
    if "government" in c:
        return "government"
    if "product" in c or "open-source" in c:
        return "product-docs"
    if "industry" in c:
        return "industry"
    if "internal" in c:
        return "internal"
    return "other"


def verified_ids_from_doc():
    """Read the authoritative 'Verified in this pass' list from the doc.

    The list is a short paragraph beginning with that phrase; collect ids
    until a blank line or a heading.
    """
    text = (HIST / "bibliography-reconciliation.md").read_text(encoding="utf-8")
    ids = set()
    grab = False
    for line in text.splitlines():
        if line.startswith("Verified in this pass"):
            grab = True
        elif grab and (line.strip() == "" or line.startswith("#")):
            break
        if grab:
            ids.update(re.findall(r"\b[A-Z]\d+\b", line))
    return ids


def verification_status(bid, raw_class, verified_ids):
    if bid in verified_ids:
        return "verified"
    c = raw_class.lower()
    if "product" in c:
        return "documented-not-retested"
    if "industry" in c:
        return "industry-not-verified"
    return "unverified"


def main():
    annotated = parse_bibliography()
    bib_keys = parse_bib_keys()
    historical = parse_reconciliation()
    # Explicit annotated-id -> BibTeX key mapping lives in a data file so the
    # mapping is auditable, not hidden in code.
    bibmap_path = HIST / "bibtex-mapping.json"
    bibmap = json.loads(bibmap_path.read_text(encoding="utf-8")) if bibmap_path.is_file() else {}
    verified_ids = verified_ids_from_doc()

    by_id = {a["annotated_id"]: a for a in annotated}
    annotated_ids = [a["annotated_id"] for a in annotated]

    # historical_locations per annotated id; duplicate rows per id.
    locs, dups = {}, {}
    for row in historical:
        is_dup = "Duplicate" in row["status"]
        for bid in row["bib_ids"]:
            locs.setdefault(bid, []).append(
                {"document": row["document"], "entry_no": row["entry_no"],
                 "duplicate": is_dup})
            if is_dup:
                dups.setdefault(bid, []).append(
                    f'{row["document"]}#{row["entry_no"]}')

    # canonical records: one per annotated id (the annotated list is canonical)
    canonical = []
    for a in annotated:
        bid = a["annotated_id"]
        canonical.append({
            "canonical_id": bid,
            "source": a["source"],
            "relevance": a["relevance"],
            "evidence_class_raw": a["evidence_class"],
            "evidence_class": classify_evidence(a["evidence_class"]),
            "verification": verification_status(bid, a["evidence_class"], verified_ids),
            "historical_locations": locs.get(bid, []),
            "annotated_ids": [bid],
            "bibtex_keys": bibmap.get(bid, []),
            "duplicate_historical_rows": dups.get(bid, []),
        })

    mapped = sorted(locs.keys())
    unmapped = [i for i in annotated_ids if i not in locs]
    dup_rows = [r for r in historical if "Duplicate" in r["status"]]

    # --- lightweight validation -------------------------------------------
    issues = []
    # 1. duplicate annotated identifiers
    seen, dups_ids = set(), set()
    for i in annotated_ids:
        if i in seen:
            dups_ids.add(i)
        seen.add(i)
    for i in sorted(dups_ids):
        issues.append({"type": "duplicate_annotated_id", "id": i})
    # 2. BibTeX keys referenced by the mapping but missing from references.bib
    known_keys = set(bib_keys)
    for bid, keys in bibmap.items():
        for k in keys:
            if k not in known_keys:
                issues.append({"type": "missing_bibtex_key", "id": bid, "key": k})
    # 3. historical mappings pointing at an annotated id that does not exist
    for row in historical:
        for bid in row["bib_ids"]:
            if bid not in by_id:
                issues.append({"type": "unknown_annotated_id",
                               "row": f'{row["document"]}#{row["entry_no"]}',
                               "id": bid})
    # 4. a row marked Duplicate that does not repeat an earlier id
    seen_ids = set()
    for row in historical:
        is_dup = "Duplicate" in row["status"]
        if is_dup and not (set(row["bib_ids"]) & seen_ids):
            issues.append({"type": "duplicate_row_without_prior",
                           "row": f'{row["document"]}#{row["entry_no"]}',
                           "ids": row["bib_ids"]})
        seen_ids.update(row["bib_ids"])
    # 5. annotated entry has no evidence class
    for a in annotated:
        if not a["evidence_class"].strip():
            issues.append({"type": "missing_evidence_class", "id": a["annotated_id"]})
    # 6. every BibTeX key is either mapped from an annotated id or is the repo self-cite
    mapped_keys = {k for keys in bibmap.values() for k in keys}
    repo_self = {"daymark-readme"}
    for k in bib_keys:
        if k not in mapped_keys and k not in repo_self:
            issues.append({"type": "unmapped_bibtex_key", "key": k})

    register = {
        "generated_from": {
            "annotation": "docs/research/BIBLIOGRAPHY.md",
            "bibtex": "docs/research/references.bib",
            "reconciliation": "docs/research/historical-research/bibliography-reconciliation.md",
            "builder": "docs/research/historical-research/build-source-register.py",
        },
        "validation": {
            "issue_count": len(issues),
            "issues": issues,
        },
        "counts": {
            "annotated_entries": len(annotated),
            "bibtex_entries": len(bib_keys),
            "historical_reference_rows": len(historical),
            "duplicate_historical_rows": len(dup_rows),
            "non_duplicate_historical_rows": len(historical) - len(dup_rows),
            "distinct_mapped_annotated_ids": len(mapped),
            "annotated_ids_without_historical_mapping": len(unmapped),
        },
        "evidence_class_counts": _count(canonical, "evidence_class"),
        "verification_counts": _count(canonical, "verification"),
        "peer_reviewed_verified": sorted(
            c["canonical_id"] for c in canonical
            if c["evidence_class"] == "peer-reviewed" and c["verification"] == "verified"),
        "duplicate_rows": [
            {"document": r["document"], "entry_no": r["entry_no"],
             "bib_ids": r["bib_ids"]} for r in dup_rows],
        "sources_beyond_historical": [
            {"canonical_id": bid, "source": by_id[bid]["source"],
             "evidence_class": classify_evidence(by_id[bid]["evidence_class"])}
            for bid in unmapped],
        "canonical_sources": canonical,
        "bibtex_keys": bib_keys,
        "historical_rows": historical,
    }
    (HIST / "source-register.json").write_text(
        json.dumps(register, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8", newline="\n")

    # Generated markdown summary (statistics from the register, not hand-typed).
    ec = register["evidence_class_counts"]
    lines = [
        "# Source-register statistics (generated)",
        "",
        "Generated by `build-source-register.py` from `source-register.json`.",
        "Do not edit by hand; re-run the builder.",
        "",
        "## Counts",
        "",
    ]
    for k, v in register["counts"].items():
        lines.append(f"- {k}: **{v}**")
    lines += ["", "## Evidence classes (sum = annotated entries)", ""]
    lines.append(f"Total: **{sum(ec.values())}**")
    lines.append("")
    for k, v in ec.items():
        lines.append(f"- {k}: {v}")
    lines += ["", "## Verification", ""]
    for k, v in register["verification_counts"].items():
        lines.append(f"- {k}: {v}")
    pv = register["peer_reviewed_verified"]
    lines += ["", f"Verified peer-reviewed entries ({len(pv)}): " + ", ".join(pv), "",
              "## Validation", ""]
    if issues:
        for i in issues:
            lines.append(f"- issue: {i}")
    else:
        lines.append("- no issues found")
    (HIST / "register-stats.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

    print(json.dumps(register["counts"], indent=2))
    print("evidence classes:", ec, "sum=", sum(ec.values()))
    print("peer-reviewed verified:", pv)
    print("validation issues:", len(issues))
    for i in issues:
        print("  ", i)


def _count(records, key):
    out = {}
    for r in records:
        out[r[key]] = out.get(r[key], 0) + 1
    return dict(sorted(out.items()))


if __name__ == "__main__":
    main()