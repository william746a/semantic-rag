"""Pipeline B tests: vocab linking, entity extraction, graph store, and the
gate/preference join guardrails (DECISIONS 0006/0008). All offline."""

from __future__ import annotations

from semrag.domains.vocab import VocabTerm, Vocabulary, load_vocab
from semrag.interfaces import QueryConstraint, QueryIntent
from semrag.model import SearchHit
from semrag.query.constraints import extract_constraints
from semrag.query.join import GatePreferenceJoin, PassThroughJoin
from semrag.stages.entity_vocab import VocabEntityExtractor
from semrag.stages.parser_markdown import MarkdownParser
from semrag.stores.sqlite_graph import SQLiteGraphStore

VOCAB = Vocabulary(
    domain="recruiting",
    terms=(
        VocabTerm("fintech", "Domain", ("payments", "banking", "trading")),
        VocabTerm("healthcare", "Domain", ("patient-facing", "clinical")),
        VocabTerm("python", "TechStack"),
        VocabTerm("kubernetes", "TechStack", ("k8s",)),
    ),
)

RESUME = (
    "# Alice\n\n## Experience\n\n"
    "- Staff Engineer at PayRail (payments): scaled the settlement service.\n\n"
    "## Skills\n\n- Proficient in Python and Kubernetes.\n"
)


def _hit(chunk_id: str, doc_id: str, score: float) -> SearchHit:
    return SearchHit(chunk_id=chunk_id, doc_id=doc_id, role="_plain", score=score)


# --- vocabulary --------------------------------------------------------------------


def test_vocab_normalize_and_expand() -> None:
    assert VOCAB.normalize("payments", "Domain").canonical == "fintech"
    assert VOCAB.normalize("K8S", "TechStack").canonical == "kubernetes"
    assert VOCAB.normalize("cobol", "TechStack") is None
    # Fuzzy expansion: canonical + aliases; unknown value degrades to itself.
    assert "banking" in VOCAB.expand("fintech", "Domain")
    assert VOCAB.expand("cobol") == {"cobol"}


def test_real_vocab_loads() -> None:
    vocab = load_vocab("recruiting")
    assert vocab.normalize("payments", "Domain").canonical == "fintech"
    assert vocab.normalize("postgres", "TechStack").canonical == "postgresql"


# --- entity extraction (vocab scan) ------------------------------------------------


def test_vocab_extractor_entities_once_mentions_as_edges() -> None:
    doc = MarkdownParser().parse("alice", RESUME, doc_type="recruiting")
    entities, mentions = VocabEntityExtractor(VOCAB).extract(doc)
    by_key = {(e.canonical_name, e.type) for e in entities}
    # Canonicalized: "payments" links to fintech; employer from the "at X (y)" form.
    assert ("fintech", "Domain") in by_key
    assert ("python", "TechStack") in by_key
    assert ("kubernetes", "TechStack") in by_key
    assert ("PayRail", "Employer") in by_key
    # Mentions are standoff: offsets slice back to real text.
    for m in mentions:
        assert doc.source_text[m.start : m.end], m
    payrail = next(m for m in mentions if m.canonical_name == "PayRail")
    assert doc.source_text[payrail.start : payrail.end] == "PayRail"


# --- graph store ------------------------------------------------------------------


def _populated_graph() -> SQLiteGraphStore:
    graph = SQLiteGraphStore()
    doc = MarkdownParser().parse("alice", RESUME, doc_type="recruiting")
    entities, mentions = VocabEntityExtractor(VOCAB).extract(doc)
    graph.upsert_entities(entities)
    graph.add_mentions(mentions)
    return graph


def test_graph_docs_with_and_dimensions_known() -> None:
    graph = _populated_graph()
    assert "alice" in graph.docs_with("Domain", {"fintech"})
    assert graph.docs_with("Domain", {"healthcare"}) == {}
    # Confidence gating: employer mention is 0.85, cut above that.
    assert "alice" in graph.docs_with("Employer", {"payrail"}, min_confidence=0.8)
    assert graph.docs_with("Employer", {"payrail"}, min_confidence=0.9) == {}
    assert graph.dimensions_known("alice") == {"Domain", "TechStack", "Employer"}


# --- constraint extraction ---------------------------------------------------------


def test_constraints_default_to_preference_gate_on_marker() -> None:
    prefs = extract_constraints("engineers with python and k8s experience", VOCAB)
    assert {(c.dimension, c.value, c.kind) for c in prefs} == {
        ("TechStack", "python", "preference"),
        ("TechStack", "kubernetes", "preference"),
    }
    gates = extract_constraints("must have python experience", VOCAB)
    assert gates[0].kind == "gate"


# --- the join ---------------------------------------------------------------------


def test_join_preference_boosts_matched_doc() -> None:
    graph = _populated_graph()
    join = GatePreferenceJoin(graph, VOCAB, beta=0.5)
    intent = QueryIntent(
        raw="fintech experience",
        constraints=(QueryConstraint(raw="fintech", dimension="Domain", value="fintech"),),
    )
    hits = [_hit("c1", "bob", 0.9), _hit("c2", "alice", 0.8)]
    result = join.join(intent, hits, k=2)
    # Alice matches the fintech preference (via "payments") and overtakes bob.
    assert [h.doc_id for h in result.hits] == ["alice", "bob"]
    assert any(a.get("boosted") for a in result.audit)


def test_join_gate_prioritizes_known_presence_never_drops_silently() -> None:
    graph = _populated_graph()
    join = GatePreferenceJoin(graph, VOCAB)
    intent = QueryIntent(
        raw="must have python",
        constraints=(
            QueryConstraint(
                raw="python",
                dimension="TechStack",
                value="python",
                kind="gate",
                confidence_threshold=0.6,
            ),
        ),
    )
    # alice is known-present for python; bob/carol are unknown (no extractions).
    # k=1 so the known-present stratum can fill k (otherwise the ladder relaxes).
    hits = [_hit("c1", "bob", 0.99), _hit("c2", "alice", 0.5), _hit("c3", "carol", 0.4)]
    result = join.join(intent, hits, k=1)
    # Known-present stratum outranks unknowns regardless of raw score...
    assert [h.doc_id for h in result.hits] == ["alice"]
    # ...and every hit that fell out of top-k carries an audit reason naming the gate.
    dropped = [a for a in result.audit if "dropped" in a]
    assert {a["dropped"] for a in dropped} == {"bob", "carol"}
    assert all("python" in str(a.get("reason")) for a in dropped)


def test_join_relaxation_ladder_when_gated_set_below_k() -> None:
    """Absence is unknown, never excluded: with k > known-present hits, gates relax
    to preferences and unknown docs stay in the results (DECISIONS 0008)."""
    graph = _populated_graph()
    join = GatePreferenceJoin(graph, VOCAB)
    intent = QueryIntent(
        raw="must have python",
        constraints=(
            QueryConstraint(raw="python", dimension="TechStack", value="python", kind="gate"),
        ),
    )
    hits = [_hit("c1", "bob", 0.9), _hit("c2", "alice", 0.5)]
    result = join.join(intent, hits, k=5)
    assert {h.doc_id for h in result.hits} == {"alice", "bob"}, "unknown doc must survive"
    assert any("relaxed_gates" in a for a in result.audit)


def test_passthrough_join_cuts_to_k() -> None:
    hits = [_hit(f"c{i}", f"d{i}", 1.0 - i / 10) for i in range(5)]
    out = PassThroughJoin().join(QueryIntent(raw="q"), hits, k=3)
    assert len(out.hits) == 3 and not out.audit
