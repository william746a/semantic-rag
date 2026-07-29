"""Bound facets: extraction, aggregation, and the binding that makes it worth doing.

DECISIONS 0011 / MISSION section 2. The claim under test is not "we can store a
duration" - it is that a duration is bound to the technology and the employer it was
spent on, so five years *of Python* is distinguishable from five years at an employer
where Python was touched once.
"""

from __future__ import annotations

from semrag.domains.vocab import VocabTerm, Vocabulary
from semrag.interfaces import QueryConstraint, QueryIntent
from semrag.model import SearchHit
from semrag.query.facet_ops import extract_facet_ops
from semrag.query.join_facet import CompositionJoin
from semrag.stages.facets import BundleExtractor
from semrag.stages.parser_markdown import MarkdownParser
from semrag.stores.sqlite_graph import SQLiteGraphStore

VOCAB = Vocabulary(
    "recruiting",
    (
        VocabTerm("python", "TechStack"),
        VocabTerm("java", "TechStack"),
        VocabTerm("fintech", "Domain", ("payments",)),
        VocabTerm("logistics", "Domain", ()),
    ),
)

# One candidate with five years of Python at ONE employer; one with the same total
# spread over two employers; one with a long tenure where Python appears only briefly.
BOUND = (
    "# B\n\n## Experience\n\n"
    "- Staff Engineer at Corvus (payments), 2019-01 to 2024-01: owned the ledger in Python.\n"
)
SPLIT = (
    "# S\n\n## Experience\n\n"
    "- Engineer at Alpha (logistics), 2019-01 to 2021-07: built jobs in Python.\n"
    "- Engineer at Beta (logistics), 2021-08 to 2024-02: built more jobs in Python.\n"
)
LATE = (
    "# L\n\n## Experience\n\n"
    "- Engineer at Gamma (logistics), 2018-01 to 2023-06: ran the platform in Java.\n"
    "- Principal at Gamma (logistics), 2023-07 to 2024-06: moved reporting to Python.\n"
)


def _graph() -> SQLiteGraphStore:
    graph = SQLiteGraphStore()
    extractor = BundleExtractor(VOCAB)
    for doc_id, text in (("bound", BOUND), ("split", SPLIT), ("late", LATE)):
        doc = MarkdownParser().parse(doc_id, text, "recruiting")
        graph.add_bundles(extractor.extract(doc))
    return graph


def test_bundle_binds_facets_to_one_span() -> None:
    doc = MarkdownParser().parse("bound", BOUND, "recruiting")
    bundles = BundleExtractor(VOCAB).extract(doc)
    assert len(bundles) == 1
    b = bundles[0]
    assert b.values_of("Employer") == ("Corvus",)
    assert b.values_of("Domain") == ("fintech",)  # normalized from "payments"
    assert b.values_of("TechStack") == ("python",)
    assert b.months == 60
    # Standoff: the bundle addresses source text, it does not copy it (DECISIONS 0001).
    assert doc.source_text[b.start : b.end].startswith("- Staff Engineer at Corvus")


def test_per_group_separates_one_employer_from_several() -> None:
    """The binding distractor test, in miniature.

    `bound` and `split` have the SAME total Python months. Only `bound` has them at a
    single employer, and nothing but per-group aggregation can tell them apart.
    """
    graph = _graph()
    totals = graph.months_per_doc("TechStack", "python")
    per_employer = graph.months_per_doc("TechStack", "python", per_group="Employer")

    assert totals["bound"] == totals["split"] == 60, "fixtures must have equal totals"
    assert per_employer["bound"] == 60
    assert per_employer["split"] == 30  # largest single employer, not the sum
    assert per_employer["late"] == 11


def test_bound_with_requires_the_same_bundle() -> None:
    """`python at a fintech employer` must not match python-somewhere + fintech-somewhere."""
    graph = _graph()
    unbound = graph.months_per_doc("TechStack", "python")
    bound = graph.months_per_doc("TechStack", "python", bound_with=(("Domain", "fintech"),))
    assert set(unbound) == {"bound", "split", "late"}
    assert set(bound) == {"bound"}, "only the fintech employment carries python"


def test_earliest_use_supports_before_comparisons() -> None:
    graph = _graph()
    earliest = graph.earliest_use("TechStack", "python")
    assert earliest["bound"] == "2019-01"
    assert earliest["late"] == "2023-07"


def test_facet_ops_parse_the_four_operators() -> None:
    def one(q: str) -> QueryConstraint:
        ops = extract_facet_ops(q, VOCAB)
        assert len(ops) == 1, f"expected one op for {q!r}, got {ops}"
        return ops[0]

    op = one("candidates with 5 or more years of python")
    assert (op.op, op.months, op.per_group) == ("sum_at_least", 60, None)

    op = one("5 or more years of python at a single employer")
    assert (op.op, op.months, op.per_group) == ("sum_at_least", 60, "Employer")

    op = one("python for three or more years at a single fintech employer")
    assert (op.op, op.months, op.per_group) == ("sum_at_least", 36, "Employer")
    assert op.bound_with == (("Domain", "fintech"),), "the domain must BIND, not just filter"

    op = one("who has the most python experience")
    assert op.op == "max"

    op = one("engineers who used python before 2021")
    assert (op.op, op.before_month) == ("before", "2021-01")

    # A query with no aggregation must produce nothing, so ordinary categorical
    # retrieval is untouched.
    assert extract_facet_ops("python engineer for a logistics product", VOCAB) == ()


def test_composition_outranks_but_never_drops_on_absence() -> None:
    """Soft over hard (DECISIONS 0008): a non-qualifying doc is demoted, not deleted."""
    graph = _graph()
    join = CompositionJoin(graph)
    intent = QueryIntent(
        raw="q",
        constraints=(
            QueryConstraint(
                raw="q",
                dimension="TechStack",
                value="python",
                op="sum_at_least",
                months=60,
                per_group="Employer",
            ),
        ),
    )
    hits = [
        SearchHit(chunk_id="c1", doc_id="split", role="_plain", score=0.9),
        SearchHit(chunk_id="c2", doc_id="late", role="_plain", score=0.8),
        SearchHit(chunk_id="c3", doc_id="bound", role="_plain", score=0.1),
    ]
    result = join.join(intent, hits, k=3)
    assert [h.doc_id for h in result.hits][0] == "bound", "qualifying doc must lead"
    assert {h.doc_id for h in result.hits} == {"bound", "split", "late"}, "nothing dropped"
    assert any(a.get("composition") == "sum_at_least" for a in result.audit)


def test_composition_is_inert_without_aggregation() -> None:
    """No compositional constraint => the join must not touch the ranking."""
    graph = _graph()
    hits = [
        SearchHit(chunk_id="c1", doc_id="split", role="_plain", score=0.9),
        SearchHit(chunk_id="c2", doc_id="bound", role="_plain", score=0.1),
    ]
    result = CompositionJoin(graph).join(QueryIntent(raw="q"), hits, k=2)
    assert [h.doc_id for h in result.hits] == ["split", "bound"]
