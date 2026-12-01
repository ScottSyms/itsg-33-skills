---
name: itsp-control-identifier
description: Identify applicable ITSP.10.03x (ITSG-33) security and privacy controls for a codebase, infrastructure configuration, or system architecture, and classify control inheritance.
---

# ITSP control identifier

Produce an Applicability Matrix of ITSP.10.033 controls for the target repository, with
inheritance classified, while keeping catalogue lookups small.

## Tooling (read first)

All catalogue data comes from the `itsp` CLI (compact JSON). Run `itsp …`; if it is not on
PATH, run `"$ITSP_SUITE_DIR/bin/itsp" …`. If both fail, stop and tell the user to install the
suite (see its README). Never quote control wording or GC values from memory.

| Need | Command |
| --- | --- |
| Discover | `itsp search "<keywords>" --profile medium --limit 6 [--family XX]` |
| Fetch text + ODPs | `itsp get AC-02,AC-03,AU-02 --with-odp` (max 10 IDs per call) |
| Baseline counts | `itsp family-summary` |

Rules:
- Never read `data/raw/*`, `*.duckdb`, or the HTML/OSCAL sources directly.
- Batch IDs comma-separated; never call `get` once per control.
- Do not pass `--verbose` unless a rationale truly needs the discussion text.
- `PT` (privacy) and `PM` (program management) are **not allocated** to the ITSP.10.033-01
  Medium baseline, so `--profile medium` returns nothing for them. When the system handles
  personal information, also run `itsp search "<keywords>" --profile all --family PT --limit 6`
  and label those rows "Privacy (outside Medium baseline)".

## Protocol

1. **Inheritance cache.** If `.security/inheritance.yaml` exists in the target repo, load it
   and skip to step 2. Otherwise inspect infrastructure manifests (Kubernetes, Helm, Terraform,
   cloud configs, CI) and write `.security/inheritance.yaml`, starting from
   `references/inheritance-defaults.yaml` (in this skill's directory): `PE`, `PS`, `AT`, `CP`,
   `MP` default to inherited; adjust `environment`, providers, and the `shared_families`
   layers to what the manifests actually show. Tell the user the file was created.
2. **Component extraction.** Scan the code/architecture and list the technical surfaces that
   exist: Authentication/IAM, Session management, Audit logging, Cryptography/TLS, Network
   boundary, Input validation, Supply chain/dependencies, Privacy/PII, Configuration/secrets.
   Record a repo path for each. Skip surfaces with no evidence.
3. **Targeted search.** 1–2 searches per surface, e.g.
   `itsp search "multi-factor authentication" --profile medium --limit 6`. Keep candidates
   whose title plausibly matches the surface; drop the rest without fetching them.
4. **Batch retrieval.** Remove candidates in fully inherited families. Fetch the remainder in
   batches of ≤10: `itsp get <IDs> --with-odp`. Use the statement to confirm applicability.
5. **Deliverable.** A Markdown table:

   | Control ID | Title | Responsibility | Applicable Repo Path / Component | Rationale |
   | --- | --- | --- | --- | --- |

   - Responsibility: `System-Specific` (implemented in this repo), `Shared` (family listed in
     `shared_families`, or platform + app both act), `Inherited` (family in
     `inherited_families`; list these once per family, not per control).
   - Rationale: one sentence tying a statement clause to the component.
   - Finish with a short list of unresolved ODPs (`"gc"` absent) the team must decide.

Hand off: implementation → `itsp-control-implementer`; SRTM → `itsp-doc-generator`.
