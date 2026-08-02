"""Answer-level scoring: does the provisioned window actually answer the need?

Every metric in this project up to now scores *retrieval* — which units were admitted and
how they were ranked. The token-efficiency claim ("the same quality of output on a
fraction of the tokens") is a claim about **output**, and retrieval nDCG cannot settle it:
a window can rank the right chunks highly and still omit the fact the answer needs, or
carry it and be too diffuse to use.

Two answerers, deliberately:

- `ExtractiveAnswerer` treats the provisioned window itself as the answer. It needs no
  model, so it is deterministic, free, and runnable in a container with no API key. What
  it measures is the **ceiling**: the evidence that is present in the window at all. No
  downstream model can do better than the material it was given.
- `LLMAnswerer` asks a model to answer from the window and nothing else. What it measures
  is the **realised** quality.

The gap between them is the model's contribution, and keeping them separate is what stops
a budget claim from silently becoming a claim about one model on one day. A curve built
from the extractive answerer alone is still a real result — "evidence available per token"
— provided it is not described as answer quality.

Scored against the golden set's `relevant_texts`, which is the only answer ground truth
this project has. That makes `evidence_recall` the primary number: the share of the gold
evidence that reached the answer. Precision against gold spans is deliberately NOT the
headline — gold spans are minimal proof, not model answers, so a correct answer that adds
a sentence of context is not wrong (FINDINGS §0.1's minimal-proof policy).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol

import structlog

from semrag.eval import metrics
from semrag.eval.harness import apply_budget, build_index
from semrag.eval.loader import GoldenQuery, load_golden
from semrag.eval.stats import PairedDelta, paired_bootstrap
from semrag.experiments import build_experiment
from semrag.interfaces import EmbeddingModel
from semrag.model import IngestArtifacts, SearchHit

log = structlog.get_logger(__name__)

_TOKEN = re.compile(r"[a-z0-9]+")

# Tokens that carry no evidence and would inflate recall on any fluent answer. Kept
# deliberately short: a stoplist is a thumb on the scale, and every word removed here is
# a word the metric can no longer notice missing.
_STOPWORDS = (
    "a an the and or of in on at to for with by is are was were be been it its this "
    "that as from has have had not but"
)
_STOP = frozenset(_STOPWORDS.split())


def _content(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]


def evidence_recall(answer: str, gold_texts: Sequence[str], *, threshold: float = 0.6) -> float:
    """Share of gold evidence spans whose content reached the answer.

    Per span, the fraction of its content tokens present in the answer; a span counts as
    delivered once that fraction clears `threshold`. Graded per span and thresholded
    rather than pooled over all tokens, because "four of five facts, one missing entirely"
    and "all five facts, each slightly paraphrased" are different failures and pooling
    hides the first.
    """
    if not gold_texts:
        return 0.0
    answer_tokens = set(_content(answer))
    delivered = 0
    for text in gold_texts:
        tokens = _content(text)
        if not tokens:
            continue
        share = sum(1 for t in tokens if t in answer_tokens) / len(tokens)
        if share >= threshold:
            delivered += 1
    return delivered / len(gold_texts)


@dataclass
class AnswerScore:
    query: str
    bucket: str | None
    evidence_recall: float
    answer_f1: float
    answer_words: int
    window_words: int
    n_provisions: int


@dataclass
class AnswerEvalResult:
    experiment: str
    domain: str
    answerer: str
    budget_words: int | None
    k: int
    evidence_recall: float = 0.0
    answer_f1: float = 0.0
    mean_window_words: float = 0.0
    mean_answer_words: float = 0.0
    per_query: list[AnswerScore] = field(default_factory=list)
    per_bucket: dict[str, float] = field(default_factory=dict)


class Answerer(Protocol):
    name: str

    def answer(self, need: str, window: str) -> str: ...


class ExtractiveAnswerer:
    """The window is the answer. Measures evidence availability, not answer quality.

    This is the ceiling for any downstream model: it cannot use what it was not given.
    Reported under its own name so no table can quietly present it as model output.
    """

    name = "extractive"

    def answer(self, need: str, window: str) -> str:
        return window


_ANSWER_SYSTEM = (
    "Answer the question using ONLY the numbered context provisions supplied. Quote the "
    "specific facts that support your answer. If the provisions do not contain the "
    "answer, say so plainly rather than guessing. Reply with the answer text only."
)


class LLMAnswerer:
    """Answer from the window and nothing else. Needs OPENROUTER_KEY; disk-cached."""

    name = "llm"

    def __init__(self, client: object, system: str = _ANSWER_SYSTEM) -> None:
        self._client = client
        self._system = system

    def answer(self, need: str, window: str) -> str:
        prompt = f"QUESTION\n{need}\n\nPROVISIONS\n{window}"
        return str(self._client.complete(prompt, system=self._system))  # type: ignore[attr-defined]


def render_window(hits: Sequence[SearchHit], artifacts: IngestArtifacts) -> str:
    """One numbered line per provision, in rank order — what the model would receive."""
    lines = []
    for i, hit in enumerate(hits, start=1):
        if hit.chunk_id not in artifacts.chunks:
            continue
        text = " ".join(artifacts.text_of_chunk(hit.chunk_id).split())
        roles = "/".join(artifacts.roles_of_chunk(hit.chunk_id)) or "untagged"
        lines.append(f"[{i}] ({roles}) {text}")
    return "\n".join(lines)


def run_answer_eval(
    experiment_name: str,
    domain_name: str,
    *,
    answerer: Answerer | None = None,
    budget_words: int | None = None,
    k: int | None = None,
    model: EmbeddingModel | None = None,
    queries: Sequence[GoldenQuery] | None = None,
) -> AnswerEvalResult:
    """Score answers built from each query's provisioned window against its gold spans.

    Only queries carrying `relevant_texts` are scored — without gold evidence there is
    nothing to check an answer against, and counting them as zero would make the score a
    measure of golden-set coverage instead of answer quality.
    """
    from semrag.domains import get_domain
    from semrag.embedding import build_embedding_model
    from semrag.settings import load_settings

    settings = load_settings()
    k = k or settings.top_k
    answerer = answerer or ExtractiveAnswerer()
    domain = get_domain(domain_name)
    model = model or build_embedding_model(settings)
    experiment = build_experiment(experiment_name, domain)
    store, artifacts = build_index(experiment, domain_name, model)
    retriever = experiment.build_retriever(model, store, domain, artifacts)

    golden = [gq for gq in (queries or load_golden(domain_name)) if gq.relevant_texts]
    result = AnswerEvalResult(
        experiment=experiment_name,
        domain=domain_name,
        answerer=answerer.name,
        budget_words=budget_words,
        k=k,
    )
    for gq in golden:
        out = retriever.retrieve(gq.query, k)
        hits = apply_budget(out.hits, artifacts, budget_words)
        window = render_window(hits, artifacts)
        text = answerer.answer(gq.query, window)
        gold_texts = [s.text for s in gq.relevant_texts]
        result.per_query.append(
            AnswerScore(
                query=gq.query,
                bucket=gq.bucket,
                evidence_recall=evidence_recall(text, gold_texts),
                answer_f1=metrics.token_f1(text, gold_texts),
                answer_words=len(text.split()),
                window_words=sum(
                    len(artifacts.text_of_chunk(h.chunk_id).split())
                    for h in hits
                    if h.chunk_id in artifacts.chunks
                ),
                n_provisions=len(hits),
            )
        )

    per = result.per_query
    if per:
        result.evidence_recall = sum(q.evidence_recall for q in per) / len(per)
        result.answer_f1 = sum(q.answer_f1 for q in per) / len(per)
        result.mean_window_words = sum(q.window_words for q in per) / len(per)
        result.mean_answer_words = sum(q.answer_words for q in per) / len(per)
        for bucket in sorted({q.bucket for q in per if q.bucket}):
            rows = [q for q in per if q.bucket == bucket]
            result.per_bucket[str(bucket)] = sum(q.evidence_recall for q in rows) / len(rows)
    log.info(
        "answer_eval_done",
        experiment=experiment_name,
        answerer=answerer.name,
        budget=budget_words,
        evidence_recall=round(result.evidence_recall, 3),
        window_words=round(result.mean_window_words, 1),
    )
    return result


def budget_curve(
    experiment_name: str,
    domain_name: str,
    budgets: Sequence[int | None],
    *,
    answerer: Answerer | None = None,
    k: int | None = None,
) -> list[AnswerEvalResult]:
    """The same system at several budgets — the shape the token claim is actually about.

    Deliberately one experiment across budgets rather than two experiments at different
    budgets: FINDINGS §2.2's headline ("typed admission reaches a higher ceiling on 30% of
    the budget") compares `role_aware` at 95w against `baseline` at 317w, which moves the
    policy and the budget at once. Whatever that number is, it is not "the same system on
    fewer tokens", and only this shape can be.
    """
    from semrag.embedding import build_embedding_model
    from semrag.settings import load_settings

    model = build_embedding_model(load_settings())
    return [
        run_answer_eval(
            experiment_name,
            domain_name,
            answerer=answerer,
            budget_words=b,
            k=k,
            model=model,
        )
        for b in budgets
    ]


def compare_answers(
    a: AnswerEvalResult,
    b: AnswerEvalResult,
    metric: str = "evidence_recall",
    *,
    resamples: int = 10_000,
    seed: int = 0,
) -> PairedDelta:
    """Paired bootstrap interval for `b` minus `a` on a per-query answer metric.

    The efficiency claim is a comparison — "this window at 143 words does what that one
    does at 343" — and a comparison without an interval is a number, not evidence. Pairs
    align by query text, so the two runs may differ in experiment, budget, or answerer.
    """
    by_query = {q.query: q for q in b.per_query}
    xs: list[float] = []
    ys: list[float] = []
    for score_a in a.per_query:
        score_b = by_query.get(score_a.query)
        if score_b is None:
            continue
        xs.append(float(getattr(score_a, metric)))
        ys.append(float(getattr(score_b, metric)))
    if not xs:
        raise ValueError("no queries in common between the two answer evals")
    return paired_bootstrap(xs, ys, metric=metric, resamples=resamples, seed=seed)


def render_budget_curve(results: Sequence[AnswerEvalResult]) -> str:
    if not results:
        return "(no results)"
    head = results[0]
    ceiling = max(r.evidence_recall for r in results)
    lines = [
        f"Answer eval: {head.experiment} on {head.domain}  |  answerer={head.answerer}  "
        f"|  k={head.k}  |  n={len(head.per_query)} queries with gold evidence",
    ]
    if head.answerer == "extractive":
        lines.append(
            "answerer=extractive: the window IS the answer, so this is the CEILING "
            "(evidence available per token), not answer quality."
        )
    lines.append("")
    lines.append(
        f"{'budget':>8}  {'window_w':>9}  {'ev_recall':>10}  "
        f"{'answer_f1':>10}  {'% of ceiling':>13}"
    )
    lines.append("-" * 60)
    for r in results:
        budget = "uncapped" if r.budget_words is None else str(r.budget_words)
        share = (r.evidence_recall / ceiling * 100.0) if ceiling else 0.0
        lines.append(
            f"{budget:>8}  {r.mean_window_words:>9.1f}  {r.evidence_recall:>10.3f}  "
            f"{r.answer_f1:>10.3f}  {share:>12.1f}%"
        )
    return "\n".join(lines)
