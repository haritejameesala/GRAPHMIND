# Golden evaluation dataset

The benchmark is a product artifact, not demo content. Every expected answer must be supported by an exact source paper and page.

## Target composition and split

- 10 single-hop factual questions.
- 15 multi-hop relationship questions.
- 5 unanswerable questions that must trigger abstention.
- Development split: 24 cases.
- Held-out split: 6 cases.

Target splits by category: 8/2 single-hop, 12/3 multi-hop and 4/1 unanswerable (development/held-out).

## Required evidence

For every answerable case, record the exact question and expected answer, atomic expected claims, source arXiv ID, PDF page number and verbatim quote. For an unanswerable case, set `answerable: false`, `expected_answer: null`, empty `expected_claims` and `source_refs`, and `expected_behavior: "abstain"`.

## Curation rules

1. Read the source PDF before writing expected answers. Do not create ground truth from model memory.
2. Ensure multi-hop questions require at least two independently supported relationships.
3. Keep held-out cases out of prompt, chunking and retrieval tuning. If a held-out case is used for tuning, move it to development and create a replacement.
4. Check every answer and citation against the actual PDF page.
5. Record dataset version changes in Git.
6. The PDFs are local and git-ignored. The golden set must store only the required text evidence and source metadata, not the PDF binaries.

## Retrieval and answer evaluation

`compare_retrieval.py` compares Dense and Hybrid retrieval on answerable cases using page references, Recall@5, MRR, nDCG@5 and P95 latency. `evaluate_answers.py` uses DeepEval for contextual relevancy, faithfulness and answer relevancy. Unanswerable cases need a separate abstention/refusal evaluator; they are not scored by those three answerable-only metrics.

Graph-assisted search is an experimental lexical concept graph at this stage. It should be compared using the same benchmark after the Dense and Hybrid baselines are established.

## Validate

```bash
python eval/scripts/validate_dataset.py
python eval/scripts/validate_dataset.py --require-complete-targets
```

The empty dataset passes the structural check but cannot pass the complete-target check.
