# Egyptian legal RAG benchmark

The first dataset contains reviewed Arabic excerpts from the supplied Egyptian Civil Code PDF and Civil Aviation Law scan. The aviation Markdown is an OCR transcription of the scan. Corrections and source fingerprints live alongside the source files.

## Dataset

- `datasets/egyptian_law_v1/sources.json` records the supplied files, edition scope, and fingerprints.
- `passages.jsonl` contains the indexed text, one-based PDF pages, article labels including amended suffixes, and instrument-qualified evidence IDs. Text has editorial spacing and spelling normalization. The source pages remain the reference.
- `dev.jsonl` contains 12 tuning cases. `test.jsonl` contains 20 held-out cases. Both have Arabic and English questions, known evidence, and cases where the indexed excerpts give no answer.
- `corpus.txt` is a readable export of the structured text. Rebuild it with `python -m eval.dataset --export` and validate the snapshot with `python -m eval.dataset`.

PDF page numbers refer to the digital file. One aviation scan page can contain two printed pages. The benchmark covers these supplied editions and selected provisions. Ground-truth answers describe what the excerpts support and carry no claim about a later consolidated version of either law.
