# Using the ITSP skills in an agent harness

This guide covers how to drive the suite from Claude Code. Other Agent Skills harnesses work the
same way. The skills only need two things from the harness: it can read files, and it can run
shell commands.

## 1. How the pieces fit

```
you ──prompt──▶ harness ──matches description──▶ SKILL.md loaded (~600 tokens)
                                  │
                                  ├─ runs `itsp search/get/assess` ──▶ DuckDB (local)
                                  │        ◀── compact JSON (100–1,300 tokens)
                                  └─ reads/edits your repo
```

- At startup the harness loads only each skill's `name` and `description` (about 20 words each).
- The full `SKILL.md` loads when your request matches a description, or when you invoke the
  skill by name.
- The catalogue itself never enters context. The agent asks `itsp` for the few controls it
  needs.

## 2. One-time setup

```bash
cd ~/code/itsg-33-skills
mise install && mise run install && mise run fetch && mise run build
ln -s "$PWD/bin/itsp" ~/.local/bin/itsp
mkdir -p ~/.claude/skills && ln -s "$PWD"/skills/itsp-* ~/.claude/skills/
```

**Install into one project only.** To share the skills with a team, symlink or copy them into
the project's `.claude/skills/` instead.

**Skip permission prompts for queries.** `itsp` is read-only, so you can allow it in
`~/.claude/settings.json` (or the project's `.claude/settings.json`):

```json
{ "permissions": { "allow": ["Bash(itsp:*)"] } }
```

**Other harnesses.** Point the harness at the `skills/` folders, or symlink them into its own
skills directory. `itsp` must be on the PATH that the agent's shell sees. If it isn't, export
`ITSP_SUITE_DIR=~/code/itsg-33-skills` and the skills fall back to `$ITSP_SUITE_DIR/bin/itsp`.

**Check the setup.** Start a new session, which is needed because skills load at startup, and
run:

```bash
itsp family-summary --format tsv | head -3
```

## 3. The standard workflow

Run these from inside the repository you want to assess, not from this suite.

### Step 1: identify controls (`itsp-control-identifier`)

> Use itsp-control-identifier on this repo. It's a Protected B web API on AKS behind
> the departmental Entra ID tenant.

Or type `/itsp-control-identifier`. The skill works through these steps:

1. It looks for `.security/inheritance.yaml`. If the file doesn't exist, it reads your
   Terraform/Helm/K8s manifests and writes one from the defaults. PE, PS, AT, CP, MP and PM are
   marked inherited, and AU, SC, IA and CM are marked shared.
   **Review this file and commit it.** Every later run trusts it.
2. It lists the technical surfaces it can actually see: authentication, sessions, logging, TLS,
   network policy, dependencies, PII.
3. It runs one or two searches per surface:
   `itsp search "session termination inactivity" --profile medium --limit 6`.
4. It fetches the survivors in one batch: `itsp get AC-11,AC-12,IA-02,... --with-odp`.
5. It returns an **Applicability Matrix** (Control ID, Title, Responsibility, Repo path,
   Rationale), followed by the list of ODPs that have no GC value.

Useful additions to the prompt:
- "Include privacy controls" makes it also search PT with `--profile all`. PT isn't in the
  Medium baseline.
- "Only AU and SC" scopes the search with `--family`.

### Step 2: implement or fix (`itsp-control-implementer`)

> Implement AC-07 and AC-12 in this service using itsp-control-implementer.

The skill works through these steps:

1. It fetches `itsp get AC-07,AC-12 --with-enhancements --with-odp`.
2. It checks each clause (A., B., …) against your code and config, and marks each one
   met, partial or missing.
3. It makes the changes, using GC values where they exist. For example, AC-07 has
   `[ODP AC-07_odp.01: of a maximum of 5]`, so the lockout threshold becomes 5. Where an ODP
   is `unset`, it chooses a configurable value and tells you.
4. It runs `itsp assess AC-07,AC-12` and adds comments or tests that tie each change to
   the TEST/EXAMINE objects:
   ```python
   # ITSP AC-07 A (ODP AC-07_odp.01 = 5): lockout threshold — TEST: mechanisms implementing AC-07
   ```
5. It reports a table: clause, before → after, files, ODP values used.

Organizational clauses, such as "develop a policy" or "assign roles", come back as open items.
The skill won't invent documents.

### Step 3: document (`itsp-doc-generator`)

> Generate SRTM entries for the System-Specific and Shared controls from the matrix,
> into docs/security/srtm.md.

The skill works through these steps:

1. It loads `assets/srtm-template.md` and `assets/control-statement-rubric.md`.
2. It runs batched `get --with-enhancements --with-odp` and `assess` calls.
3. It looks for real evidence (config files, tests, CI jobs) and checks that each path exists.
   Anything it can't prove becomes `[GAP: Evidence Required]`.
4. It writes statements in third-person present tense, with an ODP table for each control
   (GC Suggested vs Implemented), and maps each clause to EXAMINE, INTERVIEW or TEST.
5. It checks the result against the rubric and tells you how many gaps remain.

Run it again after fixing gaps. It rebuilds the entries from the current repo state.

## 4. Prompts that work well

| Goal | Prompt |
| --- | --- |
| Quick lookup | "What does ITSP say for SC-08 and its Medium enhancements? Use itsp." |
| GC value check | "What's the GC suggested value for AC-02(03) inactivity disable?" |
| Targeted gap check | "Check our Helm chart against SC-07 and SC-08 only. Don't change anything." |
| Single-control fix | "/itsp-control-implementer IA-05(01) for the password policy in auth/." |
| Assessor prep | "/itsp-doc-generator for AU-02, AU-03, AU-06, AU-12; list the gaps first." |
| Canadian specifics | "What does ITSP add for privileged remote access?" (finds `AC-17(400)`) |

## 5. Calling the CLI yourself

Agents use the same commands you would:

```bash
itsp search "audit record content" --limit 5          # discovery, ~150 tokens
itsp get AU-03 --with-odp                               # statement + ODPs
itsp get AU-03 --with-enhancements --verbose            # + discussion & related
itsp assess AU-03 --objectives                          # + determination statements
itsp --format tsv family-summary --profile all          # whole-catalogue counts
```

| ID input | Normalized to |
| --- | --- |
| `ac-2`, `AC-2`, `AC-02` | `AC-02` |
| `ac-2.1`, `AC-2(1)` | `AC-02(01)` |

## 6. Keeping token use low

- **Batch IDs.** Ten IDs per call is the cap. Ten controls with ODPs cost about 1,200 tokens in
  one call. Ten separate calls cost more, because each one adds its own tool-call overhead.
- **Leave `--verbose` off** unless you need the discussion text. It roughly doubles the output.
- **Commit `.security/inheritance.yaml`.** It removes about a third of the baseline before
  any lookup.
- **Large controls.** `get AC-02 --with-enhancements --with-odp` is the biggest common call,
  at about 1,350 tokens. Fetch AC-02 on its own, not in a batch of ten.
- **Don't let the agent open** `data/raw/` or the `.duckdb` file. The skills forbid it, and
  `.claudeignore` blocks it in this repo. If you vendor the suite into another repo, add those
  paths to that repo's ignore files too.

## 7. Caveats to tell assessors

- **Assessment objects** come from **NIST SP 800-53A**, because ITSP.10.033-02 isn't published
  yet. The output is tagged `"src":"NIST-800-53A"`, and the SRTM header says so.
- **ODP numbers** (`AC-02_odp.01`) follow the order of the placeholders in the CCCS text. They
  aren't official identifiers.
- **Few GC suggested values.** Only about 17 ODPs have one in ITSP.10.033-01. Every `unset`
  value needs an organizational decision.
- **Medium profile only.** Membership reflects the profile as scraped on the build date. The
  database's `meta` table records the build time and the sha256 of each source file.

## 8. Maintenance

```bash
mise run fetch -- --refresh && mise run build && mise run test   # pull catalogue updates
```

When ITSP.10.033-02 is published, add a parser for it in `scripts/itsp_parse.py` and load it
in `build_db.py` with `source='ITSP.10.033-02'`. The CLI and the skills don't need to change.

## 9. Troubleshooting

| Symptom | Fix |
| --- | --- |
| Skill not offered | Start a new session; check `ls ~/.claude/skills`; name it explicitly (`/itsp-control-identifier`). |
| `itsp: command not found` | `ln -s …/bin/itsp ~/.local/bin/itsp`, or export `ITSP_SUITE_DIR`. |
| `{"error":"venv missing…"}` | `mise install && mise run install` in the suite directory. |
| `{"error":"database not found…"}` | `mise run fetch && mise run build`. |
| `max 10 IDs per call` | Expected; split the batch. |
| Search finds nothing for privacy | PT is outside the Medium baseline; add `--profile all --family PT`. |
