"""Generate the synthetic PDF documents and the document register: python scripts/run_documents.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tii.docgen import generate_all  # noqa: E402

reg = generate_all()
print(reg[["doc_id", "doc_type", "pages", "file_name"]].to_string(index=False))
