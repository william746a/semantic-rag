"""A1 (structural): a small, dependency-free Markdown parser.

Produces a structural skeleton of typed elements with offsets into source_text.
The interface is ready for Unstructured.io / Docling to replace this later.
"""

from __future__ import annotations

import re

from semrag.model import Document, StructuralElement, TextRef, new_id

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_LIST_ITEM = re.compile(r"^\s*([-*+]|\d+\.)\s+\S")
_FENCE = re.compile(r"^\s*```")


class MarkdownParser:
    def parse(self, doc_id: str, source_text: str, doc_type: str) -> Document:
        elements: list[StructuralElement] = []
        # Stack of (depth, element_id) for heading-based nesting.
        heading_stack: list[tuple[int, str]] = []

        line_starts = _line_starts(source_text)
        lines = source_text.splitlines()

        i = 0
        in_code = False
        code_start_line = 0
        para_start_line: int | None = None

        # Skip a leading YAML front-matter block (metadata, e.g. `date:`); it is
        # consumed by the temporalizer, not a structural element to chunk.
        if lines and lines[0].strip() == "---":
            for j in range(1, len(lines)):
                if lines[j].strip() == "---":
                    i = j + 1
                    break

        def current_parent() -> str | None:
            return heading_stack[-1][1] if heading_stack else None

        def flush_paragraph(end_line_exclusive: int) -> None:
            nonlocal para_start_line
            if para_start_line is None:
                return
            start = line_starts[para_start_line]
            end = _line_end(line_starts, source_text, end_line_exclusive - 1)
            text = source_text[start:end]
            if text.strip():
                elements.append(
                    StructuralElement(
                        element_id=new_id("el"),
                        kind="Paragraph",
                        text_ref=TextRef(start=start, end=end),
                        parent_id=current_parent(),
                        depth=len(heading_stack),
                    )
                )
            para_start_line = None

        while i < len(lines):
            line = lines[i]

            if _FENCE.match(line):
                if not in_code:
                    flush_paragraph(i)
                    in_code = True
                    code_start_line = i
                else:
                    in_code = False
                    start = line_starts[code_start_line]
                    end = _line_end(line_starts, source_text, i)
                    elements.append(
                        StructuralElement(
                            element_id=new_id("el"),
                            kind="CodeBlock",
                            text_ref=TextRef(start=start, end=end),
                            parent_id=current_parent(),
                            depth=len(heading_stack),
                        )
                    )
                i += 1
                continue

            if in_code:
                i += 1
                continue

            heading = _HEADING.match(line)
            if heading:
                flush_paragraph(i)
                depth = len(heading[1])
                while heading_stack and heading_stack[-1][0] >= depth:
                    heading_stack.pop()
                start = line_starts[i]
                end = _line_end(line_starts, source_text, i)
                el_id = new_id("el")
                kind = "Title" if depth == 1 else "Section"
                elements.append(
                    StructuralElement(
                        element_id=el_id,
                        kind=kind,
                        text_ref=TextRef(start=start, end=end),
                        parent_id=current_parent(),
                        depth=depth,
                    )
                )
                heading_stack.append((depth, el_id))
                i += 1
                continue

            if _LIST_ITEM.match(line):
                flush_paragraph(i)
                start = line_starts[i]
                end = _line_end(line_starts, source_text, i)
                elements.append(
                    StructuralElement(
                        element_id=new_id("el"),
                        kind="ListItem",
                        text_ref=TextRef(start=start, end=end),
                        parent_id=current_parent(),
                        depth=len(heading_stack),
                    )
                )
                i += 1
                continue

            if line.strip() == "":
                flush_paragraph(i)
                i += 1
                continue

            if para_start_line is None:
                para_start_line = i
            i += 1

        flush_paragraph(len(lines))

        return Document(
            doc_id=doc_id,
            source_text=source_text,
            doc_type=doc_type,
            structural_skeleton=tuple(elements),
        )


def _line_starts(text: str) -> list[int]:
    starts = [0]
    for idx, ch in enumerate(text):
        if ch == "\n":
            starts.append(idx + 1)
    return starts


def _line_end(line_starts: list[int], text: str, line_idx: int) -> int:
    if line_idx + 1 < len(line_starts):
        # End just before the newline of this line.
        return line_starts[line_idx + 1] - 1
    return len(text)
