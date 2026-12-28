# Golden evaluation dataset

The benchmark is a product artifact, not demo content. Every expected answer must be supported by an exact source paper and page.

## Target composition and split

- 10 single-hop factual questions.
- 15 multi-hop relationship questions.
- 5 unanswerable questions that must trigger abstention.
- Development split: 24 cases.
- Held-out split: 6 cases.

Target splits by category: 8/2 single-hop, 12/3 multi-hop and 4/1 unanswerable (development/held-out).

## Candidate paper corpus

`papers.json` contains candidate arXiv identifiers to review. These are not yet verified as a final corpus. Run:

```bash
python eval/scripts/download_candidate_papers.py
```

PDF files are saved under `data/papers/`, which is git-ignored. Check each title, version, page numbering, licence and relevance before using it.

## Required evidence

For every answerable case, record the exact question and expected answer, atomic expected claims, source arXiv ID, PDF page number, verbatim quote, and development/held-out split.

For an unanswerable case, set `answerable: false`, `expected_answer: null`, empty `expected_claims` and `source_refs`, and `expected_behavior: "abstain"`.

## Curation rules

1. Read each source before writing the expected answer. Do not generate ground truth from model memory.
2. Ensure multi-hop questions require at least two documented relationships.
3. Keep held-out cases out of prompt, chunking and retrieval tuning. If a held-out case is used for tuning, move it to development and create a replacement.
4. Check every answer and citation against the actual PDF page.
5. Record dataset version changes in Git.

## Validate

```bash
python eval/scripts/validate_dataset.py
python eval/scripts/validate_dataset.py --require-complete-targets
```

The empty dataset passes the structural check but cannot pass the complete-target check.
