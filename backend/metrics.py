"""
Retrieval metrics, implemented from scratch.

Relevance is judged at PAGE level: a retrieved chunk is relevant if its (class, chapter, page)
is one of the gold source pages for the question. Each gold page can be 'found' only once, so
extra chunks from the same page do not inflate scores.
"""
import math


def relevance_flags(retrieved, gold):
    gold_set = {(g["class"], g["chapter"], int(g["page"])) for g in gold}
    found, flags = set(), []
    for c in retrieved:
        key = (c["class"], c["chapter"], int(c["page"]))
        if key in gold_set and key not in found:
            found.add(key)
            flags.append(1)
        else:
            flags.append(0)
    return flags, len(gold_set)


def hit_at_k(flags, k):
    """1 if at least one relevant page is in the top k."""
    return 1.0 if any(flags[:k]) else 0.0


def recall_at_k(flags, n_gold, k):
    """Fraction of gold pages found in the top k (important for multi-concept questions)."""
    return sum(flags[:k]) / n_gold if n_gold else 0.0


def reciprocal_rank(flags):
    for i, f in enumerate(flags):
        if f:
            return 1.0 / (i + 1)
    return 0.0


def ndcg_at_k(flags, n_gold, k):
    dcg = sum(f / math.log2(i + 2) for i, f in enumerate(flags[:k]))
    idcg = sum(1 / math.log2(i + 2) for i in range(min(n_gold, k)))
    return dcg / idcg if idcg else 0.0


def score_query(retrieved, gold, ks=(1, 3, 5, 10)):
    flags, n_gold = relevance_flags(retrieved, gold)
    out = {"mrr": reciprocal_rank(flags)}
    for k in ks:
        out[f"hit@{k}"] = hit_at_k(flags, k)
        out[f"recall@{k}"] = recall_at_k(flags, n_gold, k)
        out[f"ndcg@{k}"] = ndcg_at_k(flags, n_gold, k)
    return out


def average(rows):
    if not rows:
        return {}
    return {k: sum(r[k] for r in rows) / len(rows) for k in rows[0]}
