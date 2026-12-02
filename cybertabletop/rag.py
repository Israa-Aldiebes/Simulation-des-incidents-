import argparse
import hashlib
import json
import logging
import os
import re
from functools import lru_cache
from uuid import uuid4

from cybertabletop.config import ROOT

EXPECTED = ("CISA_Ransomware", "ENISA_Methodology", "NIST")
RUNTIME = ROOT / "runtime"
NIST_FINAL_SHA256 = "e5593d6bb85daecec7e8d9549400c7b3473bcc3f06e469c82218073afa7fba2d"


def passages(text, size=145, overlap=35):
    words = re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", text).split()
    for start in range(0, len(words), size - overlap):
        yield " ".join(words[start:start + size])
        if start + size >= len(words):
            break


def inspect(folder=ROOT / "data"):
    import pymupdf

    audit, rows, seen = [], [], set()
    for name in EXPECTED:
        files = sorted(p for p in folder.glob(f"{name}*") if p.is_file())
        if not files:
            audit.append({"file": name, "status": "absent"})
        for path in files:
            item = {"file": path.name}
            try:
                if path.suffix.lower() != ".pdf":
                    raise ValueError("Extension non PDF")
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                with pymupdf.open(path) as pdf:
                    if pdf.needs_pass:
                        raise ValueError("PDF protégé")
                    pages = [page.get_text(sort=True) for page in pdf]
                cover = " ".join(" ".join(pages[:3]).lower().split())
                item.update(pages=len(pages), extrait=" ".join(pages[0].split())[:240], sha256=digest)
                if not cover:
                    raise ValueError("Aucun texte extrait des premières pages")
                if name == "NIST" and not (
                    "800-61r3" in cover and "april 2025" in cover
                    and "initial public draft" not in cover and "withdrawn" not in cover
                ):
                    raise ValueError("La couverture ne correspond pas au NIST SP 800-61 Rev. 3 final")
                if name == "NIST":
                    item["identique_au_pdf_nist_final"] = digest == NIST_FINAL_SHA256
                if name == "ENISA_Methodology" and not ("enisa" in cover and "exercise" in cover):
                    raise ValueError("Document différent de la méthodologie ENISA attendue")
                if name == "CISA_Ransomware" and not ("cisa" in cover and "ransomware" in cover):
                    raise ValueError("Document différent du guide CISA attendu")
                if digest in seen:
                    raise ValueError("Doublon d'un document déjà accepté")
                seen.add(digest)
                item["status"] = "accepté"
                for page, content in enumerate(pages, 1):
                    rows.extend({"document": path.name, "page": page, "passage": chunk}
                                for chunk in passages(content))
            except (RuntimeError, ValueError, OSError, IndexError) as exc:
                item["status"] = str(exc)
            audit.append(item)
    return audit, rows


@lru_cache
def encoder():
    home = RUNTIME / "hf"
    os.environ.setdefault("HF_HOME", str(home))
    from sentence_transformers import SentenceTransformer

    model = "sentence-transformers/all-MiniLM-L6-v2"
    cache = home / "hub"
    repository = cache / "models--sentence-transformers--all-MiniLM-L6-v2"
    revision = repository / "refs" / "main"
    if revision.exists():
        snapshot = repository / "snapshots" / revision.read_text(encoding="utf-8").strip()
        if (snapshot / "model.safetensors").is_file() and (snapshot / "modules.json").is_file():
            return SentenceTransformer(str(snapshot), device="cpu", local_files_only=True)
    return SentenceTransformer(model, device="cpu", cache_folder=str(cache))


def client():
    import chromadb

    return chromadb.PersistentClient(path=str(RUNTIME / "chroma"))


def reindex(rows):
    if not rows:
        raise ValueError("Aucun passage valide à indexer")
    digest = hashlib.sha256(json.dumps(rows).encode()).hexdigest()[:22]
    collection = client().get_or_create_collection(f"references-{digest}", embedding_function=None)
    batch_size = 64
    for offset in range(0, len(rows), batch_size):
        batch = rows[offset:offset + batch_size]
        documents = [r["passage"] for r in batch]
        collection.upsert(
            ids=[f"p-{offset + i}" for i in range(len(batch))],
            documents=documents,
            embeddings=encoder().encode(documents, normalize_embeddings=True).tolist(),
            metadatas=[{"document": r["document"], "page": r["page"]} for r in batch],
        )
    pointer = RUNTIME / f"rag-index-{uuid4().hex}.tmp"
    pointer.write_text(collection.name, encoding="utf-8")
    pointer.replace(RUNTIME / "rag-index.txt")


def search(query, limit=4, document=None):
    pointer = RUNTIME / "rag-index.txt"
    if not pointer.exists():
        return []
    try:
        collection = client().get_collection(pointer.read_text(encoding="utf-8"), embedding_function=None)
        filters = {"where": {"document": document}} if document else {}
        matches = collection.query(
            query_embeddings=encoder().encode([query], normalize_embeddings=True).tolist(),
            n_results=min(limit, collection.count()),
            **filters,
        )
        return [dict(meta, passage=chunk) for meta, chunk in
                zip(matches["metadatas"][0], matches["documents"][0])]
    except Exception as exc:
        logging.getLogger(__name__).warning("Index RAG indisponible (%s)", type(exc).__name__)
        return []


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit", action="store_true")
    parser.add_argument("--query", help="Chercher dans le dernier index validé")
    parser.add_argument("--document", help="Limite la recherche au nom exact d’un PDF indexé")
    args = parser.parse_args()
    if args.query:
        print(json.dumps(search(args.query, document=args.document), ensure_ascii=True, indent=2))
        raise SystemExit(0)
    audit, rows = inspect()
    print(json.dumps(audit, ensure_ascii=True, indent=2))
    print(f"{len(rows)} passages admissibles")
    if not args.audit:
        reindex(rows)
