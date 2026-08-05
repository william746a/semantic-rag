"""The provision record and the ledger that assembles a window from provisions.

PREAMBLE §3 defines a provision as "always typed, addressed, and attributed — never an
anonymous string", and §6.1 defines the ledger as the record of every admit/demote/evict
decision with a `cause` (the responsible policy) and a `reason`.

The whole point of this module is `origin`. Every CP measurement so far ran on provisions
stamped `retrieved`, so the unification premise — authored instruction, retrieved
documents, tool results and turn history as one class of provision under one budget — has
never been exercised even once. With two origins in one ledger, the premise becomes a
comparison between two budget policies:

- `partitioned` reserves the authored block. This is what a system with separate
  "prompt" and "retrieved context" tooling does, and it is the status quo everywhere.
- `unified` puts every origin under one policy, so authored context can be evicted to
  make room for evidence. This is what unification actually buys, operationally.

**What this can and cannot measure.** The difference between those two policies is the
*cost* of authored context, measured exactly. Its *benefit* is behavioural — instructions
change how a model acts, not which facts are available — and no instrument in this project
can see that. So a unified-beats-partitioned result here is an upper bound on the value of
unification, never a verdict on it. Read `evidence_recall` accordingly.

Standoff survives (DECISIONS 0001/0002): a provision carries an address, never a copy.
Authored context lives in a file under `data/authored/` and is addressed by offsets like
everything else — which is itself part of the premise under test, since a unified
discipline that needed a second representation for authored text would already have failed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Origin = Literal["authored", "retrieved", "tool", "history", "derived"]
Authority = Literal["governing", "advisory", "referential", "inert"]
Stability = Literal["invariant", "role-scoped", "task-scoped", "turn-scoped"]
Disposition = Literal["admitted", "demoted", "evicted", "quarantined"]
BudgetPolicy = Literal["unified", "partitioned"]


@dataclass(frozen=True)
class Provision:
    """One unit of context, typed and addressed. PREAMBLE §3's provision record."""

    provision_id: str
    origin: Origin
    doc_id: str  # provenance: source id ...
    start: int  # ... plus offsets. Never a copy of the text.
    end: int
    text: str  # resolved from the address at assembly time, for rendering only
    role: tuple[str, ...] = ()
    authority: Authority = "referential"
    stability: Stability = "task-scoped"
    score: float = 0.0
    cost_words: int = 0
    # Why this provision is a candidate at all — set by its supplier, not by the budget.
    supply_cause: str = "score"
    supply_reason: str = ""


@dataclass(frozen=True)
class LedgerEntry:
    provision: Provision
    disposition: Disposition
    cause: str  # the POLICY responsible; unattributable decisions are the bug
    reason: str


@dataclass
class Window:
    """One assembled window plus the full ledger that produced it."""

    entries: list[LedgerEntry] = field(default_factory=list)
    budget_words: int | None = None
    policy: BudgetPolicy = "unified"

    @property
    def admitted(self) -> list[Provision]:
        return [e.provision for e in self.entries if e.disposition == "admitted"]

    @property
    def words(self) -> int:
        return sum(p.cost_words for p in self.admitted)

    def words_by_origin(self) -> dict[str, int]:
        """Budget spend per origin — the number a partitioned system cannot report."""
        out: dict[str, int] = {}
        for p in self.admitted:
            out[p.origin] = out.get(p.origin, 0) + p.cost_words
        return out

    def by_cause(self, disposition: Disposition = "evicted") -> dict[str, int]:
        """Per-policy loss: how many provisions each policy is responsible for removing."""
        out: dict[str, int] = {}
        for e in self.entries:
            if e.disposition == disposition:
                out[e.cause] = out.get(e.cause, 0) + 1
        return out

    def render(self) -> str:
        """The window as the model would receive it, numbered and typed."""
        lines = []
        for i, p in enumerate(self.admitted, start=1):
            roles = "/".join(p.role) or "untagged"
            text = " ".join(p.text.split())
            lines.append(f"[{i}] ({p.origin}/{roles}) {text}")
        return "\n".join(lines)


def assemble(
    provisions: list[Provision],
    *,
    budget_words: int | None = None,
    policy: BudgetPolicy = "unified",
) -> Window:
    """Admit provisions under one budget; evict the rest with an attributable cause.

    `partitioned` admits every `authored` provision before the budget applies, so the
    authored block is inviolable and retrieval truncates into whatever is left. This is
    what a system with separate prompt and retrieved-context tooling does: the two cannot
    trade against each other because nothing owns both.

    `unified` considers every origin under one budget in descending `score`, so an
    authored provision that is not worth its tokens is evicted like any other. Authored
    provisions carry the priority their supplier gave them (0.0 by default, i.e. below
    every retrieved hit), which is the setting most favourable to unification and is
    chosen for exactly that reason.

    **Eviction order is not layout order.** The two policies differ only in which
    provisions survive; the surviving set is recorded, and rendered, in the order the
    caller supplied. Reordering the window here would fuse admission with layout, and
    CP-H5 measured layout as worth a great deal on its own (nDCG 0.896 → 0.657 on
    identical document sets), so a difference between these policies must not be able to
    smuggle in a layout effect.

    Truncation stops at the first overflow rather than skipping ahead to smaller
    provisions. That keeps the admitted set a prefix of the consideration order, which is
    what makes the budget curve monotone and therefore readable as a curve.
    """
    window = Window(budget_words=budget_words, policy=policy)
    dispositions: dict[str, LedgerEntry] = {}
    used = 0

    order = list(provisions)
    if policy == "partitioned":
        # Reserved first and unconditionally: an inviolable block is admitted even when
        # it alone exceeds the budget, which is the honest model of a fixed prompt.
        for p in provisions:
            if p.origin == "authored":
                dispositions[p.provision_id] = LedgerEntry(
                    p, "admitted", "reserved", "authored context is not evictable"
                )
                used += p.cost_words
        order = [p for p in provisions if p.origin != "authored"]
    else:
        order = sorted(provisions, key=lambda p: -p.score)

    capped = False
    for p in order:
        overflows = budget_words is not None and used + p.cost_words > budget_words
        if capped or (overflows and dispositions):
            capped = True
            dispositions[p.provision_id] = LedgerEntry(
                p, "evicted", "budget", f"admitting would exceed the {budget_words}w budget"
            )
            continue
        # A supplier that omits a reason still gets one: §6.1's contract is that EVERY
        # decision is attributable, and a blank reason is an unattributable admission.
        dispositions[p.provision_id] = LedgerEntry(
            p, "admitted", p.supply_cause, p.supply_reason or f"admitted by {p.supply_cause}"
        )
        used += p.cost_words

    # Ledger order follows the caller's supply order, so the window renders identically
    # under both policies apart from what each one dropped.
    window.entries = [dispositions[p.provision_id] for p in provisions]
    return window
