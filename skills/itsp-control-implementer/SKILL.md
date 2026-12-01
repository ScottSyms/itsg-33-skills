---
name: itsp-control-implementer
description: Implement or remediate specific ITSP.10.03x (ITSG-33) security and privacy controls in application code, IaC, or Kubernetes configurations using official ODP parameters.
---

# ITSP control implementer

Close gaps against named ITSP.10.033 controls by changing code or configuration, using the
catalogue's exact wording and the ITSP.10.033-01 (Medium) suggested ODP values.

## Tooling (read first)

Run `itsp …`; if not on PATH, `"$ITSP_SUITE_DIR/bin/itsp" …`. If both fail, stop and tell the
user to install the suite. Never read `data/raw/*` or `*.duckdb` directly.

| Need | Command |
| --- | --- |
| Normative text + enhancements + ODPs | `itsp get <IDs> --with-enhancements --with-odp` (≤10 IDs) |
| Assessment methods/objects | `itsp assess <IDs>` (add `--objectives` for determination statements) |

Reading `get --with-odp` output:
- Placeholders appear inline as `[ODP AC-07_odp.01: of a maximum of 5]`; `unset` means the
  Medium profile gives no value; the organization must choose one.
- `odp[].gc` is the GC suggested value; `odp[].fmt` hints the type (`duration`, `count`,
  `one of: a|b`). `gc_values_raw` is the profile's original text; trust it over `gc` if they
  disagree.
- `enh` lists only enhancements selected for the Medium profile (`--profile all` for others).
- `assess` output is derived from NIST SP 800-53A (`"src":"NIST-800-53A"`) because
  ITSP.10.033-02 is not yet published. Say so when you cite it.

## Protocol

1. **Fetch the normative spec.** `itsp get <TARGET_IDs> --with-enhancements --with-odp` in one
   batched call. Never rely on memory for control wording or GC thresholds.
2. **Gap inspection.** For each lettered clause (A., B., …) and each listed enhancement, find
   the code/config that satisfies it: middleware, auth config, Helm values, Terraform modules,
   NetworkPolicies, CI. Note each clause as `met`, `partial`, or `missing`, with the file.
3. **Implement.** Make the smallest concrete changes that satisfy every missing clause of the
   base control and each Medium-profile enhancement:
   - Use the `gc` value whenever one exists (e.g. lockout after 5 attempts); if `unset`, pick a
     defensible value, make it configurable, and flag it for the user.
   - Prefer configuration over custom code; don't weaken existing controls.
   - Clauses that are organizational (policy, roles, procedures) cannot be met in code: list
     them for the user instead of inventing documents.
4. **Verification mapping.** Run `itsp assess <TARGET_IDs>`. For each change, add a brief
   comment or test that ties it to the control, e.g.
   `# ITSP AC-07 A (ODP AC-07_odp.01=5): lockout threshold; TEST: mechanisms implementing AC-07`.
   Prefer automated tests that exercise the `TEST` objects; reference config files for
   `EXAMINE`.
5. **Report.** A table `Control | Clause | Status before → after | Files | ODP values used`,
   then open items (unset ODPs, organizational clauses, things you could not verify).
