import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT_DATASET = HERE / "datasets" / "egyptian_law_v1"


def read_records(path):
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def fingerprint(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def corpus_text(passages):
    sections = []
    for entry in passages:
        metadata = entry["metadata"]
        pages = ", ".join(map(str, metadata["source_pages"]))
        article = metadata["article"].replace("-bis", " مكرراً")
        sections.append(
            f"## {metadata['source_title']} | المادة {article} | PDF {pages}\n"
            f"مرجع الدليل: {metadata['evidence_id']}\n{entry['text']}"
        )
    return "\n\n".join(sections) + "\n"


def validate(directory=DEFAULT_DATASET):
    manifest = json.loads((directory / "sources.json").read_text(encoding="utf-8"))
    sources = manifest["sources"]
    for key, entry in sources.items():
        path = ROOT / entry["path"]
        if fingerprint(path) != entry["sha256"]:
            raise ValueError(f"{key}: source PDF fingerprint mismatch")
        if entry.get("ocr_path") and fingerprint(ROOT / entry["ocr_path"]) != entry["ocr_sha256"]:
            raise ValueError(f"{key}: OCR source fingerprint mismatch")

    passages = read_records(directory / "passages.jsonl")
    evidence = {}
    for passage in passages:
        metadata = passage["metadata"]
        source = metadata["source_id"]
        key = metadata["evidence_id"]
        pages = metadata["source_pages"]
        if (source not in sources or key != f"{source}:{metadata['article']}" or key in evidence
                or not passage["text"].strip() or not pages or pages != sorted(set(pages))
                or any(type(page) is not int or not 1 <= page <= sources[source]["pages"] for page in pages)):
            raise ValueError(f"Invalid or duplicate passage: {key}")
        evidence[key] = source
    if set(evidence.values()) != set(sources):
        raise ValueError("Each source must contain indexed evidence")

    cases = {}
    known_ids = set()
    for split, count, answers in (("dev", 6, 4), ("test", 10, 8)):
        cases[split] = read_records(directory / f"{split}.jsonl")
        totals = Counter()
        answer_totals = Counter()
        languages = Counter()
        for case in cases[split]:
            key, source, ids = case["id"], case["source_id"], case["evidence_ids"]
            answerable = case["expected_outcome"] == "answer"
            if (case["split"] != split or key in known_ids or source not in sources
                    or case["language"] not in ("ar", "en") or not case["question"].strip()
                    or not case["reference"].strip() or case["expected_outcome"] not in ("answer", "abstain")
                    or bool(ids) != answerable or len(set(ids)) != len(ids)
                    or any(evidence.get(item) != source for item in ids)):
                raise ValueError(f"Invalid question or wrong instrument in evidence: {key}")
            known_ids.add(key)
            totals[source] += 1
            answer_totals[source] += answerable
            languages[case["language"]] += 1
        if (dict(totals) != dict.fromkeys(sources, count)
                or dict(answer_totals) != dict.fromkeys(sources, answers) or set(languages) != {"ar", "en"}):
            raise ValueError(f"{split}: unexpected distribution")
    return passages, cases


def main():
    parser = argparse.ArgumentParser(description="Validate the pinned Egyptian legal benchmark")
    parser.add_argument("--export", action="store_true", help="Regenerate the human-readable corpus")
    args = parser.parse_args()
    passages, cases = validate()
    corpus = corpus_text(passages)
    path = HERE / "corpus.txt"
    if args.export:
        path.write_text(corpus, encoding="utf-8", newline="\n")
    elif path.read_text(encoding="utf-8") != corpus:
        parser.error("corpus.txt differs from the dataset; regenerate it with --export")
    print(f"Validated {len(passages)} passages and {sum(map(len, cases.values()))} benchmark cases")


if __name__ == "__main__":
    main()
