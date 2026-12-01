---
name: itsp-doc-generator
description: Generate assessor-ready ITSP.10.03x (ITSG-33) SRTM entries, Control Implementation Statements, and ODP parameter tables from repository code and evidence.
---

# ITSP documentation generator

Write Security Requirements Traceability Matrix (SRTM) entries and control implementation
statements backed by real evidence in the repository.

## Tooling (read first)

Run `itsp …`; if not on PATH, `"$ITSP_SUITE_DIR/bin/itsp" …`. If both fail, stop and tell the
user to install the suite. Never read `data/raw/*` or `*.duckdb` directly.

| Need | Command |
| --- | --- |
| Text + enhancements + ODPs | `itsp get <IDs> --with-enhancements --with-odp` (≤10 IDs) |
| Assessment methods | `itsp assess <IDs>` (add `--objectives` only when mapping clause-level) |

Assessment data is NIST SP 800-53A-derived (`"src":"NIST-800-53A"`) until ITSP.10.033-02 is
published; note this once in the SRTM header.

## Protocol

1. **Load template and rubric.** Read `assets/srtm-template.md` and
   `assets/control-statement-rubric.md` in this skill's directory.
2. **Scope.** Use the IDs the user gives, or the System-Specific/Shared rows of an
   Applicability Matrix from `itsp-control-identifier`. Read `.security/inheritance.yaml` if
   present; for inherited families write one inheritance row per family, not per control.
3. **Batch metadata lookup.** `itsp get <IDs> --with-enhancements --with-odp` and
   `itsp assess <IDs>`, ≤10 IDs per call, as few calls as possible.
4. **Evidence verification.** For each clause, locate concrete artifacts: source files, config,
   IaC, tests, CI jobs, policy docs. Verify that every path exists (list or read it) before you
   cite it. Never fabricate paths, line numbers, test names, or results. Where nothing proves a
   clause, write `[GAP: Evidence Required]`.
5. **Draft.** Fill the template per control and apply every rubric rule:
   - Declarative, third-person present tense ("The system enforces…").
   - An ODP table for every ODP: `GC Suggested Value` (from `gc`, or `None suggested`) vs
     `Implemented Value` (from evidence, or `[GAP: Value Required]`).
   - Map each clause to `EXAMINE` / `INTERVIEW` / `TEST` using the `assess` objects.
6. **Self-check against the rubric** before returning: every clause covered, every ODP
   resolved or flagged, no unverified path. Write output where the user asks (default
   `docs/security/srtm.md`), and summarize the gaps count in chat.
