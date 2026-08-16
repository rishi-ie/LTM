# RH1 — Real-data multi-hop corpus contract

Each JSONL row has schema `parasite-v07-real-hop/1` and contains a public
runtime envelope plus evaluator-only gold. The importer rejects template,
generated, and unspecified provenance.

```json
{
  "schema": "parasite-v07-real-hop/1",
  "public": {
    "case_id": "policy-001",
    "question": "Which approval applies to this change?",
    "provenance": {"origin": "naturally_occurring", "collection": "reviewed-public-policy"},
    "documents": [
      {"source_id": "policy-a", "text": "…", "source_url": "https://…", "license": "…"}
    ]
  },
  "gold": {
    "answer_aliases": ["…"],
    "required_source_ids": ["policy-a", "policy-b"],
    "anchor_source_ids": ["policy-a"],
    "answer_source_id": "policy-b",
    "edges": [
      {"edge_id": "policy-a-to-b", "source_id": "policy-a", "target_id": "policy-b", "operator": "refers_to"}
    ],
    "hop_depth": 1
  }
}
```

`hop_depth` is the shortest necessary directed evidence path from the
query-bound anchor to the answer source. Do not pad a route, reuse a generated
question, or count a parallel supporting fact as another hop. Two reviewers
must agree that removing each listed bridge prevents the answer; an adjudicator
settles disagreements.

The imported corpus must have at least 50 cases at every claimed depth. Use
`prepare --development` only for mechanical development runs; it cannot create
an H95 claim.

## Candidate acquisition

The optional HotpotQA downloader creates a review queue only. It never writes
RH1 cases or promotes candidates into the headline corpus:

```bash
parasite-v07-corpus fetch-hotpot-api --limit 100 --output workspaces/parasite-v07-rh1/candidates/hotpot.jsonl
```

For a retrieval-versus-energy diagnostic, first run the ordinary Hotpot
diagnostic, then rescore its sealed sessions without any retrieval threshold,
top-k cap, or relation-expansion gate. G7 and its thresholds remain unchanged:

```bash
parasite-v07-corpus diagnostic-hotpot-all-field --input workspaces/parasite-v07-rh1/candidates/hotpot.jsonl --workspace workspaces/parasite-v07-rh1/diagnostic-hotpot
```

This is an ablation report, not an RH1 qualification result.

The real-data hop-limit diagnostic accepts the official MuSiQue-Answerable
development JSONL and samples equal 2-, 3-, and 4-hop cases while retaining all
benchmark distractor paragraphs:

```bash
parasite-v07-corpus diagnostic-musique --input musique_ans_v1.0_dev.jsonl --workspace workspaces/parasite-v07-rh1/musique-limit --per-hop 20
```

It measures complete required-support activation and graded support recall. It
does not score generated answers.

Each candidate needs a shortcut audit and two independent path annotations
before a reviewer may transcribe it into the RH1 contract.
