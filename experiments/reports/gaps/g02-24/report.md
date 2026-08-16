# G2.24 — Measured Report

**Status:** `DEVELOPMENT_ONLY`  
**Classification:** `G2.24-STORE-A / G2.24-RETRIEVAL-S`  
**Authoritative workspace:** `experiments/packages/Parasite-G2-24/var/g2-24-r2`
**Source report SHA-256:** `d336e2d2862ac87699bc2db468dbf19e4009ffc4bf65feadb9d69af8007856a7`

## Storage lane

The repaired r2 run preserved 500/500 distinct document occurrences and
9,452 exact sentence Mumbranes. Source archive equality, replay equality,
representation agreement, and one-Mumbrane-per-sentence agreement were all
1.00. The field contained zero operators and zero ports. Document compilation
used 148/148 expected encoder batches.

## Retrieval lane

Measured retrieval values were paraphrase recall@16 0.4508, invented-domain
recall@16 0.3920, and context-evidence recall@16 0.3880. Shuffling vectors
reduced non-exact recall by 0.4243, showing that geometry affected routing,
but retrieval remained below its reliability gates.

The blind recall number is invalid as a scientific retrieval result because
the adjudicated gold used source occurrence IDs while runtime predictions used
hashed sentence IDs. Exact-wording queries were also ambiguous when duplicate
sentences appeared in different documents. These are evaluator/corpus
contract defects, not evidence of optimizer performance.

G2.24 therefore validates exact sentence storage only. It does not validate
retrieval, latent reasoning, semantic extraction, or compiler adoption.
