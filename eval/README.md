# Egyptian legal RAG benchmark

The dataset contains reviewed Arabic excerpts from the supplied Egyptian Civil Code PDF and Civil Aviation Law scan. The aviation Markdown is an OCR transcription of the scan. Corrections and source fingerprints live alongside the source files.

## Dataset

- `datasets/egyptian_law_v1/sources.json` records the supplied files, edition scope, and fingerprints.
- `passages.jsonl` contains the indexed text, one-based PDF pages, article labels including amended suffixes, and instrument-qualified evidence IDs. Text has editorial spacing and spelling normalization. The source pages remain the reference.
- `dev.jsonl` contains 12 tuning cases. `test.jsonl` contains 20 held-out cases. Both have Arabic and English questions, known evidence, and cases where the indexed excerpts give no answer.
- `corpus.txt` is a readable export of the structured text. Rebuild it with `python -m eval.dataset --export` and validate the snapshot with `python -m eval.dataset`.

PDF page numbers refer to the digital file. One aviation scan page can contain two printed pages. The benchmark covers these supplied editions and selected provisions. Ground-truth answers describe what the excerpts support and carry no claim about a later consolidated version of either law.

## Run the benchmark

Run `python -m eval.dataset` and `python -m unittest discover -s tests -p test_eval_scoring.py` for credential-free checks. To evaluate a model against a running API with generation and embeddings configured, install `eval/requirements.txt` in a separate Python environment, set `OPENAI_API_KEY` and `RAG_JUDGE_MODEL`, and run `python -m eval.run --split dev --output runs/dev.json` after creating the output directory. For a comparison, seed once with `python -m eval.run --seed-only` and pass its returned ID to each run with `--project`. Use `--split test` for held-out reporting.

Reports include instrument-qualified retrieval scores, citation checks, explicit abstention, RAGAS Faithfulness and Context Recall, the separate judge rubric, answer latency, model usage, and estimated answer cost when prices are configured. Judge token usage is listed separately where the provider reports it. Empty retrieval, API errors, and scorer failures are distinguished in the report.

## OCR source review

The application binds the sidecar to the bundled 51-page scan by PDF hash, page count, and the Markdown hash. With OCR enabled, it uses the sidecar on reviewed physical PDF pages 11, 12, and 23. The remaining pages follow the normal native-text or Tesseract path. Page 23 contains printed pages 46 and 47. The OCR put those pages in reverse order and labeled the government-orders article as 32 instead of 66. The review manifest records the corrections without editing the supplied Markdown. Benchmark excerpts were reviewed separately against their page images.
