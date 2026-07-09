"""A3 rung B2: single-tree chunker (DISRetrieval-style prior-art baseline).

Emits the usual leaf chunks plus one "node" chunk per Section/Title that encloses
leaves. A node chunk's text_ref covers the heading through its last descendant leaf,
so the internal node is embedded over its subtree's raw text (a cheap stand-in for
DISRetrieval's LLM-enhanced node summaries - prior art shows the enhancement model
barely matters, eval-design section 2). Leaves point at their nearest enclosing node
chunk via parent_chunk_id for subtree expansion at retrieval.
"""

from __future__ import annotations

from semrag.model import Chunk, Document, Span, StructuralElement, TextRef, new_id
from semrag.stages._paths import leaf_elements, structural_path

_NODE_KINDS = {"Title", "Section"}


class TreeChunker:
    def chunk(self, doc: Document, spans: list[Span]) -> list[Chunk]:
        by_id = {e.element_id: e for e in doc.structural_skeleton}
        leaves = leaf_elements(doc)

        # Which Title/Section elements enclose which leaves (nearest ancestor first).
        leaves_under: dict[str, list[StructuralElement]] = {}
        nearest_node: dict[str, str] = {}  # leaf element_id -> nearest node element_id
        for leaf in leaves:
            cursor = by_id.get(leaf.parent_id) if leaf.parent_id else None
            first = True
            while cursor is not None:
                if cursor.kind in _NODE_KINDS:
                    leaves_under.setdefault(cursor.element_id, []).append(leaf)
                    if first:
                        nearest_node[leaf.element_id] = cursor.element_id
                        first = False
                cursor = by_id.get(cursor.parent_id) if cursor.parent_id else None

        # One node chunk per enclosing Title/Section, spanning heading..last leaf.
        node_chunk_ids: dict[str, str] = {}
        chunks: list[Chunk] = []
        for el_id, under in leaves_under.items():
            el = by_id[el_id]
            chunk_id = new_id("node")
            node_chunk_ids[el_id] = chunk_id
            chunks.append(
                Chunk(
                    chunk_id=chunk_id,
                    doc_id=doc.doc_id,
                    text_ref=TextRef(
                        start=el.text_ref.start,
                        end=max(leaf.text_ref.end for leaf in under),
                    ),
                    structural_path=structural_path(doc, el),
                    rhetorical_roles=(),
                    granularity="node",
                )
            )

        for leaf in leaves:
            parent_el = nearest_node.get(leaf.element_id)
            chunks.append(
                Chunk(
                    chunk_id=new_id("chunk"),
                    doc_id=doc.doc_id,
                    text_ref=TextRef(start=leaf.text_ref.start, end=leaf.text_ref.end),
                    structural_path=structural_path(doc, leaf),
                    rhetorical_roles=(),
                    parent_chunk_id=node_chunk_ids.get(parent_el) if parent_el else None,
                )
            )
        return chunks
