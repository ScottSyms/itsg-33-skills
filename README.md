# ITSP.10.03x control suite

Three Agent Skills for identifying, implementing and documenting controls from the Canadian
Centre for Cyber Security **ITSP.10.033** catalogue (successor to ITSG-33 Annex 3A) and the
**ITSP.10.033-01** Medium profile. They use very few tokens: agents never read the catalogue.
They query a local DuckDB + BM25 index through a compact JSON CLI instead.

## Data sources

The Cyber Centre does not publish OSCAL, so the build scrapes the official HTML:

| Table | Source |
| --- | --- |
| `controls`, `enhancements` | ITSP.10.033 family pages on cyber.gc.ca (20 families) |
| `in_medium_profile`, ODP `medium_default` | ITSP.10.033-01 tables 4.1–4.20 ("Selected", "Suggested placeholder values") |
| `odps` | `[Assignment: …]` / `[Selection …]` placeholders, numbered in order: `AC-02_odp.01` … |
| `assessment_procedures` | **NIST SP 800-53A Rev 5** (OSCAL, `usnistgov/oscal-content`). ITSP.10.033-02 is not published yet. The rows are tagged `source='NIST-800-53A'` |

Facts about the data:
- `PT` (privacy) and `PM` (program management) are *not allocated* to the Medium baseline, so
  `--profile medium` returns nothing for them. Use `--profile all`.
- Canadian-specific enhancements use 3-digit numbers, e.g. `AC-17(400)` Privileged accounts
  remote access. Some of them, such as the `SC-13(400–402)` Protected A/B/C items, are withdrawn
  into their base control.
- The Medium profile only gives suggested values for about 17 ODPs. Every other ODP shows as
  `unset`.
- ODP numbering is derived from the CCCS text and may not match NIST's `ac-02_odp.NN` ids.

## Setup

```bash
mise install && mise run install   # Python 3.12 venv in .venv + deps
mise run fetch                     # downloads to data/raw/ (cached; --refresh to re-pull)
mise run build                     # compiles data/itsp10033.duckdb, prints stats
mise run test
```

Make the CLI and skills available to agents:

```bash
ln -s "$PWD/bin/itsp" ~/.local/bin/itsp          # or: export ITSP_SUITE_DIR="$PWD"
ln -s "$PWD"/skills/itsp-* ~/.claude/skills/      # Claude Code (personal skills)
```

## CLI (`itsp` = `bin/itsp` → `scripts/control_cli.py`)

| Command | Output | Typical tokens* |
| --- | --- | --- |
| `itsp search "<q>" [--profile medium\|all] [--family AC] [--limit 8]` | `[{id,family,title,score}]`, max 15 hits | ~210 (8 hits) |
| `itsp get <IDs> [--with-enhancements] [--with-odp] [--verbose] [--profile all]` | statement, ODPs inlined as `[ODP AC-07_odp.01: of a maximum of 5]`, max 10 IDs | 250 (AC-07), 1,230 (10 IDs w/ ODP) |
| `itsp assess <IDs> [--objectives]` | EXAMINE / INTERVIEW / TEST objects (+ determination statements) | ~95–200 per control |
| `itsp family-summary [--profile all]` | per-family base/enhancement counts | ~470 |

\*cl100k_base proxy, measured against the real DB. `--format tsv` is available on every command.
Guidance and related controls only appear with `--verbose`. Null and empty fields are always
omitted.

## Skills

| Skill | Does |
| --- | --- |
| `itsp-control-identifier` | Writes `.security/inheritance.yaml` and builds an Applicability Matrix |
| `itsp-control-implementer` | Fixes gaps in code/IaC using GC ODP values and adds verification comments/tests |
| `itsp-doc-generator` | Writes SRTM entries and implementation statements from verified evidence (`assets/`) |

## Layout

```
bin/itsp                 CLI wrapper (resolves symlinks, uses .venv)
scripts/fetch_sources.py cyber.gc.ca + NIST download → data/raw/
scripts/itsp_parse.py    pure HTML/OSCAL parsers
scripts/build_db.py      DuckDB compiler + FK validation + FTS
scripts/control_cli.py   query CLI
skills/                  the three skills
tests/                   pytest suite + trimmed fixtures
```

`data/raw/` and `*.duckdb` are git-ignored, and also listed in `.claudeignore` / `.copilotignore`.
