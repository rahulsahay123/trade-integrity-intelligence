"""Add a term to the blocked list without writing the term itself into the repository.

Usage:  python scripts/add_blocked_term.py
It asks for the term (input is hidden) and whether it is an exact-case acronym.
"""
import getpass
import hashlib
import json
from pathlib import Path

P = Path(__file__).resolve().parent / "blocked_hashes.json"
term = getpass.getpass("Term to block (hidden): ").strip()
exact = input("Exact-case acronym, like ABC? [y/N]: ").strip().lower() == "y"
key = ("cs:" + term) if exact else ("ci:" + " ".join(term.lower().split()))
data = json.loads(P.read_text(encoding="utf-8"))
bucket = "case_sensitive" if exact else "case_insensitive"
digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
if digest not in data[bucket]:
    data[bucket].append(digest)
    P.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
print("Added." if digest else "Already present.")
