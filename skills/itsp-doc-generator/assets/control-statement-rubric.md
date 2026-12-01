# Control implementation statement rubric

Apply every rule to every control block before returning. A block that fails a MUST rule is
not finished.

## Language

1. MUST use declarative, third-person, present tense: "The system enforces…",
   "Kubernetes NetworkPolicies restrict…", "The CI pipeline blocks…".
   Not: "We will…", "The system should…", "It is planned to…".
2. MUST name the mechanism (component, setting, library, service) and where it lives.
3. MUST NOT copy the control text back as the implementation statement; describe how it is met.
4. SHOULD keep each clause to 1–3 sentences. Assessors read many of these.
5. MUST describe partial or planned work as such, with "Partially implemented:" or "Planned:",
   never in present tense as if done.

## Coverage

6. MUST address every lettered clause (A., B., …) and sub-item that applies; mark
   non-applicable clauses "Not applicable: <reason>".
7. MUST address each Medium-profile enhancement returned by `itsp get --with-enhancements`.
8. For Shared controls, MUST separate what the platform does from what the application does.
9. For organizational clauses (policy, roles, procedures), MUST reference the governing
   document or write `[GAP: Evidence Required]`; MUST NOT invent policy names.

## Parameters (ODPs)

10. MUST list every ODP for the control in the ODP table, with no omissions.
11. `GC Suggested Value` MUST come from the CLI (`gc`/`gc_values_raw`) or read "None suggested".
12. `Implemented Value` MUST be taken from evidence (config value, code constant). If unknown,
    write `[GAP: Value Required]`.
13. If the implemented value is weaker than the GC suggestion (e.g. 10 attempts vs. maximum
    of 5), MUST flag it in "Gaps and actions".

## Evidence

14. MUST cite only paths verified to exist in the repository at the documented commit.
15. MUST NOT fabricate file paths, line numbers, test names, ticket IDs, or results.
16. Every clause MUST have at least one evidence row or `[GAP: Evidence Required]`.
17. SHOULD prefer automated evidence (tests, CI checks, policy-as-code) over prose documents.

## Assessment mapping

18. MUST map each clause to at least one of `EXAMINE`, `INTERVIEW`, `TEST`, using the
    assessment objects from `itsp assess`.
19. Technical mechanisms SHOULD map to `TEST` with a concrete reproducible check (test name,
    command, or query); configuration to `EXAMINE`; roles and procedures to `INTERVIEW`.
20. MUST state once per document that assessment objects are derived from NIST SP 800-53A
    pending publication of ITSP.10.033-02.
