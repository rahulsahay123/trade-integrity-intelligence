"""Block commits that contain confidential names.

The list of blocked terms is NOT stored in this repository. Only SHA-256 fingerprints
are kept in scripts/blocked_hashes.json, so the check can run here and on GitHub
without revealing what it looks for.

Scans every file in the repository (text, .csv, .xlsx, .pdf) and file paths.
Exit code 1 if anything matches.

Usage:  python scripts/check_sensitive.py            # whole repository
        python scripts/check_sensitive.py path ...   # specific files or folders
"""
from __future__ import annotations
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HASHES = json.loads((ROOT / "scripts" / "blocked_hashes.json").read_text(encoding="utf-8"))
CS, CI = set(HASHES["case_sensitive"]), set(HASHES["case_insensitive"])
SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".pytest_cache"}
TEXT_EXT = {".py", ".md", ".txt", ".toml", ".yaml", ".yml", ".json", ".csv", ".html", ".css", ".js", ".cfg", ".ini", ""}
MAX_NGRAM = 4


def h(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def hits(text: str) -> list[str]:
    found = []
    for tok in set(re.findall(r"[A-Za-z0-9]+", text)):
        if h("cs:" + tok) in CS:
            found.append(tok)
    words = re.sub(r"[^a-z0-9]+", " ", text.lower()).split()
    seen = set()
    for n in range(1, MAX_NGRAM + 1):
        for i in range(len(words) - n + 1):
            g = " ".join(words[i:i + n])
            if g not in seen:
                seen.add(g)
                if h("ci:" + g) in CI:
                    found.append(g)
    return found


def file_text(p: Path) -> str:
    ext = p.suffix.lower()
    if ext == ".xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(p, read_only=True, data_only=True)
        parts = [" ".join(wb.sheetnames)]
        props = wb.properties
        parts += [str(getattr(props, a, "") or "") for a in ("title", "subject", "creator", "keywords", "description", "company")]
        for ws in wb.worksheets:
            for row in ws.iter_rows(values_only=True):
                parts.append(" ".join(str(v) for v in row if v is not None))
        return "\n".join(parts)
    if ext == ".pdf":
        from pypdf import PdfReader
        r = PdfReader(str(p))
        meta = " ".join(str(v) for v in (r.metadata or {}).values())
        return meta + "\n" + "\n".join((pg.extract_text() or "") for pg in r.pages)
    if ext in TEXT_EXT or p.name.startswith("."):
        try:
            return p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return ""
    return ""


def scan(paths: list[Path]) -> list[tuple[str, list[str]]]:
    bad = []
    files = []
    for base in paths:
        if base.is_file():
            files.append(base)
        else:
            files += [f for f in base.rglob("*") if f.is_file() and not (set(f.relative_to(base).parts) & SKIP_DIRS)]
    for f in files:
        rel = str(f.relative_to(ROOT)) if f.is_relative_to(ROOT) else str(f)
        found = hits(rel) + hits(file_text(f))
        if found:
            bad.append((rel, sorted(set(found))))
    return bad


def main(argv):
    targets = [Path(a).resolve() for a in argv] or [ROOT]
    bad = scan(targets)
    if bad:
        print("Blocked terms found. Remove them before committing:")
        for f, terms in bad:
            print(f"  {f}: {', '.join(terms)}")
        return 1
    print(f"Sensitive-name check passed ({len(CS) + len(CI)} blocked terms checked).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
