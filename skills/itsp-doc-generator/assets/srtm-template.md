# Security Requirements Traceability Matrix — {{SYSTEM_NAME}}

| Field | Value |
| --- | --- |
| Profile | ITSP.10.033-01 Suggested profile — Medium impact |
| Catalogue | ITSP.10.033 Security and privacy controls and assurance activities catalogue |
| Assessment basis | NIST SP 800-53A Rev 5 (stand-in until ITSP.10.033-02 is published) |
| Repository / commit | {{REPO}} @ {{COMMIT}} |
| Prepared | {{DATE}} |
| Inheritance source | `.security/inheritance.yaml` (or "none") |

## Summary

| Control ID | Title | Responsibility | Status | Gaps |
| --- | --- | --- | --- | --- |
| {{ID}} | {{TITLE}} | System-Specific / Shared / Inherited | Implemented / Partial / Planned / Inherited | {{N}} |

## Inherited families

| Family | Provider | Status | Evidence of inheritance |
| --- | --- | --- | --- |
| {{FAMILY}} | {{PROVIDER}} | Fully Inherited | {{ATTESTATION or [GAP: Evidence Required]}} |

---

<!-- Repeat this block for each System-Specific or Shared control and each selected enhancement -->

## {{ID}} — {{TITLE}}

**Responsibility:** {{System-Specific | Shared (platform: …; application: …)}}
**Implementation status:** {{Implemented | Partially implemented | Planned}}

### Control implementation statement

{{One paragraph per lettered clause, prefixed with the clause letter. Declarative, third-person,
present tense. Name the mechanism and where it lives.}}

- **A.** {{The system …}}
- **B.** {{…}}

### Organization-defined parameters

| ODP | Parameter | GC Suggested Value | Implemented Value | Evidence |
| --- | --- | --- | --- | --- |
| {{ID_odp.01}} | {{label}} | {{gc or "None suggested"}} | {{value or [GAP: Value Required]}} | {{path}} |

### Evidence

| Clause | Artifact | Type | Assessment method |
| --- | --- | --- | --- |
| A | `{{path/to/file}}` | Config / Code / Test / CI / Policy | EXAMINE / TEST / INTERVIEW |
| B | [GAP: Evidence Required] | — | — |

### Assessment mapping

| Method | Assessment objects (800-53A) | How satisfied |
| --- | --- | --- |
| EXAMINE | {{objects}} | {{artifacts above}} |
| INTERVIEW | {{roles}} | {{who to interview}} |
| TEST | {{mechanisms}} | {{test / command that demonstrates it}} |

### Gaps and actions

- {{Clause}}: {{what is missing}} — {{suggested action}}
