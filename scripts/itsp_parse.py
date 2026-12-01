"""Offline parsers: cyber.gc.ca HTML (ITSP.10.033, -01) and NIST 800-53A OSCAL -> plain dicts.

No network access, no database. Everything here is pure so it can be unit-tested
against fixtures in tests/fixtures/.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup, NavigableString, Tag

# ---------------------------------------------------------------- IDs

_ID_RE = re.compile(r"^\s*([A-Za-z]{2})-?0*(\d{1,2})(?:\s*\(\s*0*(\d{1,3})\s*\)|\.(\d{1,3}))?\s*$")


def norm_id(raw: str) -> str | None:
    """'ac-2' / 'AC-2(1)' / 'ac-2.1' / 'AC-02(01)' -> 'AC-02' / 'AC-02(01)'."""
    m = _ID_RE.match(raw)
    if not m:
        return None
    fam, base, enh1, enh2 = m.groups()
    out = f"{fam.upper()}-{int(base):02d}"
    enh = enh1 or enh2
    return f"{out}({int(enh):02d})" if enh else out


_REF_RE = re.compile(r"\b([A-Z]{2})-(\d{2})(?:\((\d{2,3})\))?")


def find_refs(text: str) -> list[str]:
    seen: dict[str, None] = {}
    for fam, base, enh in _REF_RE.findall(text):
        seen[f"{fam}-{base}" + (f"({enh})" if enh else "")] = None
    return list(seen)


def ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------- statement rendering

def _ol_labels(ol: Tag, depth: int) -> callable:
    cls = " ".join(ol.get("class") or [])
    if "upr-alph" in cls:
        return lambda i: chr(ord("A") + i) + "."
    if "lwr-alph" in cls:
        return lambda i: chr(ord("a") + i) + "."
    if "lwr-rmn" in cls:
        romans = "i ii iii iv v vi vii viii ix x xi xii".split()
        return lambda i: romans[i] + "." if i < len(romans) else f"{i+1}."
    return (lambda i: f"{i+1}.") if depth else (lambda i: chr(ord("A") + i) + ".")


def render(node, depth: int = 0) -> str:
    """Flatten HTML to compact single-line text, keeping list labels (A. / 1. / a.)."""
    if isinstance(node, NavigableString):
        return str(node)
    if not isinstance(node, Tag):
        return ""
    if node.name in ("ol", "ul"):
        lab = _ol_labels(node, depth) if node.name == "ol" else (lambda i: "-")
        items = [li for li in node.find_all("li", recursive=False)]
        return " " + " ".join(f"{lab(i)} {ws(render(li, depth + 1))}" for i, li in enumerate(items)) + " "
    if node.name == "br":
        return " "
    return "".join(render(c, depth) for c in node.children)


# ---------------------------------------------------------------- ODPs

def bracket_spans(text: str) -> list[tuple[int, int]]:
    """Outermost [ ... ] spans that are ODP placeholders (Assignment/Selection)."""
    spans, depth, start = [], 0, 0
    for i, ch in enumerate(text):
        if ch == "[":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "]" and depth:
            depth -= 1
            if depth == 0:
                inner = text[start + 1:i]
                if re.match(r"\s*(Assignment|Selection)", inner):
                    spans.append((start, i + 1))
    return spans


_UNIT_HINTS = [
    ("time period", "duration"), ("frequency", "frequency"), ("number", "count"),
    ("personnel or roles", "roles"), ("mechanisms", "mechanisms"),
]


def odp_from_placeholder(placeholder: str) -> tuple[str, str | None]:
    inner = placeholder[1:-1].strip()
    m = re.match(r"Selection\s*\(([^)]*)\)\s*:\s*(.*)", inner, re.S)
    if m:
        body = re.sub(r"\[\s*Assignment\s*:\s*(?:organization-defined\s+)?([^\]]*)\]", r"<\1>", m.group(2))
        opts = [ws(o) for o in body.split(";") if ws(o)]
        return f"Selection ({m.group(1).strip()})", "one of: " + "|".join(opts) \
            if m.group(1).strip() in ("1", "one") else "any of: " + "|".join(opts)
    label = ws(re.sub(r"^Assignment\s*:\s*", "", inner))
    label = re.sub(r"^organization-defined\s+", "", label)
    hint = next((h for k, h in _UNIT_HINTS if k in label.lower()), None)
    return label, hint


def extract_odps(target_id: str, statement: str) -> list[dict]:
    out = []
    for n, (a, b) in enumerate(bracket_spans(statement), 1):
        label, notes = odp_from_placeholder(statement[a:b])
        out.append({
            "odp_id": f"{target_id}_odp.{n:02d}",
            "target_id": target_id,
            "param_label": label,
            "constraint_notes": notes,
            "placeholder": statement[a:b],
        })
    return out


# ---------------------------------------------------------------- catalogue family page

@dataclass
class FamilyParse:
    family_id: str
    family_name: str
    controls: list[dict] = field(default_factory=list)
    enhancements: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


_CTRL_H_RE = re.compile(r"^([A-Z]{2})-(\d{2})\s+(.+)$")
_ENH_RE = re.compile(r"^\((\d{2,3})\)\s*(.+)$")


def _sections(h2: Tag) -> dict[str, list]:
    secs: dict[str, list] = {"_pre": []}
    cur = "_pre"
    for sib in h2.next_siblings:
        if isinstance(sib, Tag) and sib.name in ("h1", "h2"):
            break
        if isinstance(sib, Tag) and sib.name == "h3":
            cur = ws(sib.get_text())
            secs[cur] = []
        elif cur is not None and isinstance(sib, Tag):
            if "Top of page" in sib.get_text() and sib.name == "div":
                continue
            secs[cur].append(sib)
    return secs


def _sec_text(nodes: list) -> str:
    return ws(" ".join(render(n) for n in nodes))


def _parse_enhancements(parent_id: str, nodes: list, warnings: list) -> list[dict]:
    out = []
    for container in nodes:
        if not isinstance(container, Tag) or container.name not in ("ul", "ol"):
            continue
        for li in container.find_all("li", recursive=False):
            strong = li.find("strong", recursive=False)
            if not strong:
                continue
            m = _ENH_RE.match(ws(strong.get_text()))
            if not m:
                warnings.append(f"{parent_id}: unparsed enhancement heading {ws(strong.get_text())[:60]!r}")
                continue
            num, full_title = m.groups()
            title = full_title.split(":", 1)[1].strip() if ":" in full_title else full_title
            body = li.find(["ul", "ol"], recursive=False)
            stmt, disc, related, mode = [], [], "", "stmt"
            for item in (body.find_all("li", recursive=False) if body else []):
                lead = item.find("strong", recursive=False)
                lead_txt = ws(lead.get_text()) if lead else ""
                text = ws(render(item))
                if lead_txt.startswith("Discussion"):
                    mode = "disc"
                    disc.append(re.sub(r"^Discussion:\s*", "", text))
                elif lead_txt.startswith("Related controls"):
                    mode = "rel"
                    related = text
                elif mode == "stmt":
                    stmt.append(text)
                elif mode == "disc":
                    disc.append(text)
            statement = ws(" ".join(stmt))
            eid = f"{parent_id}({num})"
            withdrawn = statement.startswith("Withdrawn")
            out.append({
                "enhancement_id": eid,
                "parent_control_id": parent_id,
                "title": ws(title),
                "statement": statement,
                "guidance": ws(" ".join(disc)) or None,
                "related_controls": find_refs(related),
                "withdrawn": withdrawn,
            })
    return out


def parse_family_page(html: str) -> FamilyParse:
    soup = BeautifulSoup(html, "lxml")
    main = soup.find("main") or soup
    h1 = main.find("h1")
    family_name = ws(h1.get_text()) if h1 else "?"
    res = FamilyParse(family_id="?", family_name=family_name)
    for h2 in main.find_all("h2"):
        m = _CTRL_H_RE.match(ws(h2.get_text()))
        if not m:
            continue
        fam, num, title = m.groups()
        cid = f"{fam}-{num}"
        res.family_id = fam
        secs = _sections(h2)
        body_key = next((k for k in ("Control", "Activity") if k in secs), None)
        if body_key:
            statement = _sec_text(secs[body_key])
        else:
            # some pages put "Control:" / "Activity/Control:" inline before the first h3
            pre = _sec_text(secs.get("_pre", []))
            m2 = re.match(r"^(Activity/Control|Control/Activity|Control|Activity)\s*:\s*", pre)
            if m2:
                body_key = "Activity" if m2.group(1).startswith("Activity") else "Control"
            statement = pre[m2.end():] if m2 else pre
        withdrawn = statement.startswith("Withdrawn") or title.lower().startswith("withdrawn")
        if not body_key and not withdrawn:
            res.warnings.append(f"{cid}: no Control/Activity section")
        rel_txt = _sec_text(secs.get("Related controls and activities", []))
        res.controls.append({
            "control_id": cid,
            "family_id": fam,
            "family_name": family_name,
            "title": ws(title),
            "kind": (body_key or "Control").lower(),
            "statement": statement,
            "guidance": _sec_text(secs.get("Discussion", [])) or None,
            "related_controls": [r for r in find_refs(rel_txt) if r != cid],
            "withdrawn": withdrawn,
        })
        res.enhancements += _parse_enhancements(cid, secs.get("Enhancements", []), res.warnings)
    if not res.controls:
        res.warnings.append(f"{family_name}: no controls found")
    return res


# ---------------------------------------------------------------- medium profile

def parse_placeholder_values(text: str) -> list[tuple[str, str]]:
    """'C.1 C.2 frequency [at a frequency no longer than annually]' -> [('frequency', '...')].

    Bare values ('[ SSC ]') get an empty label; bracketed item refs ('[1]') are skipped.
    """
    if not text or text.strip().upper() in ("NA", "N/A"):
        return []
    segs, last = [], 0
    for m in re.finditer(r"\[([^\[\]]+)\]", text):
        value = ws(m.group(1))
        label = text[last:m.start()]
        last = m.end()
        if re.fullmatch(r"\d+", value):
            continue
        words = [w for w in label.split() if not re.fullmatch(r"\(?[A-Za-z0-9]{1,2}\)?\.?(?:\d+\)?)?", w)]
        segs.append((" ".join(words).lower(), value))
    return segs


def parse_profile_page(html: str) -> dict[str, dict]:
    soup = BeautifulSoup(html, "lxml")
    out: dict[str, dict] = {}
    for table in soup.find_all("table"):
        cap = table.find("caption")
        if not cap or not re.match(r"Table 4\.\d+", ws(cap.get_text())):
            continue
        for tr in table.find_all("tr"):
            cells = [ws(c.get_text(" ")) for c in tr.find_all(["td", "th"])]
            if len(cells) < 8 or cells[0] == "Family":
                continue
            cid = norm_id(f"{cells[0]}-{cells[1]}")
            if not cid:
                continue
            notes = cells[7] if cells[7] not in ("NA", "") else None
            out[cid] = {
                "selection": cells[5],
                "selected": cells[5].lower() == "selected",
                "placeholder_raw": cells[6] if cells[6] not in ("NA", "") else None,
                "placeholders": parse_placeholder_values(cells[6]),
                "notes": notes,
            }
    return out


def assign_defaults(odps: list[dict], placeholders: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Greedily match profile (label, value) pairs to ODPs in order by label keyword.

    Sets odp['medium_default'] in place; returns pairs that could not be matched.
    """
    unmatched, cursor = [], 0
    for label, value in placeholders:
        key = label.split("(")[0].strip()
        if key == "selection":
            key = "select"
        hit = None
        if not key:  # bare value: next unfilled ODP in order
            hit = next((i for i in range(cursor, len(odps)) if odps[i].get("medium_default") is None), None)
        for i in range(cursor, len(odps)) if hit is None and key else []:
            if odps[i].get("medium_default") is None and key and key in odps[i]["param_label"].lower():
                hit = i
                break
        if hit is None and key:  # second chance: any unfilled ODP, ignoring order
            hit = next((i for i, o in enumerate(odps)
                        if o.get("medium_default") is None and key and key in o["param_label"].lower()), None)
        if hit is None:
            unmatched.append((label, value))
        else:
            odps[hit]["medium_default"] = value
            cursor = hit + 1
    return unmatched


# ---------------------------------------------------------------- NIST SP 800-53A (OSCAL)

def _label(part: dict) -> str | None:
    return next((p["value"] for p in part.get("props", []) if p.get("name") == "label"), None)


def _leaf_objectives(part: dict) -> list[tuple[str, str]]:
    kids = [p for p in part.get("parts", []) if p.get("name") == "assessment-objective"]
    if not kids:
        return [(_label(part) or "", ws(part.get("prose", "")))] if part.get("prose") else []
    out = []
    for k in kids:
        out += _leaf_objectives(k)
    return out


def parse_nist_53a(catalog: dict) -> list[dict]:
    """Return assessment rows: {target_id, method, label, objective} from the rev5 OSCAL catalog."""
    rows = []

    def visit(ctrl: dict):
        tid = norm_id(ctrl["id"])
        if tid:
            for part in ctrl.get("parts", []):
                if part.get("name") == "assessment-objective":
                    for label, prose in _leaf_objectives(part):
                        prose = re.sub(r"\{\{\s*insert:\s*param,\s*([\w.\-]+)\s*\}\}", r"<\1>", prose)
                        rows.append({"target_id": tid, "method": "DETERMINE", "label": label, "objective": prose})
                elif part.get("name") == "assessment-method":
                    method = next((p["value"] for p in part.get("props", []) if p.get("name") == "method"), None)
                    for sub in part.get("parts", []):
                        if sub.get("name") == "assessment-objects" and method:
                            for line in re.split(r"\n\s*\n|\n", sub.get("prose", "")):
                                if ws(line):
                                    rows.append({"target_id": tid, "method": method.upper(),
                                                 "label": None, "objective": ws(line)})
        for child in ctrl.get("controls", []):
            visit(child)

    for g in catalog.get("groups", []):
        for c in g.get("controls", []):
            visit(c)
    return rows
