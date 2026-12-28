# Golden evaluation dataset

The benchmark is a product artifact, not demo content. Every expected answer must be supported by an exact source paper and page.

## Target composition

- 10 single-hop factual questions.
- 15 multi-hop relationship questions.
- 5 unanswerable questions that must trigger abstention.

## Required evidence

For every answerable case, record a stable case ID, exact question and expected answer, atomic expected claims, and source references with paper ID, PDF page number and a verbatim supporting quote. Assign each case to `development` or `held_out`.

For an unanswerable case, set `answerable: false`, `expected_answer: null`, empty `expected_claims` and `source_refs`, and `expected_behavior: "abstain"`.

## Curation rules

1. Download and version source PDFs separately from the repository if licensing does not permit redistribution.
2. Read each source before writing its expected answer. Do not generate ground truth from model memory.
3. Ensure multi-hop questions require at least two documented relationships.
4. Keep held-out cases out of prompt, chunking and retrieval tuning. If a held-out case is used for tuning, move it to development and create a replacement.
5. Check every answer and citation against the actual PDF page.
6. Record dataset version changes in Git.

## Validation

```bash
python eval/scripts/validate_dataset.py
python eval/scripts/validate_dataset.py --require-minimum 30
```

The repository starts with an empty dataset intentionally. A structurally valid but ungrounded answer key is worse than no benchmark.
