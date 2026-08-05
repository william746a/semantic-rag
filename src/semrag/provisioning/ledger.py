"""The provision record and the ledger that assembles a window from provisions.

PREAMBLE §3 defines a provision as "always typed, addressed, and attributed — never an
anonymous string", and §6.1 defines the ledger as the record of every admit/demote/evict
decision with a `cause` (the responsible policy) and a `reason`.

The whole point of this module is `origin`. Every CP measurement so far ran on provisions
stamped `retrieved`, so the unification premise — authored instruction, retrieved
documents, tool results and turn history as one class of provision under one budget — has
never been exercised even once. With several origins in one ledger, the premise becomes a
comparison between budget policies — see `BudgetPolicy` below.

**Which half each metric sees.** `evidence_recall` measures the *cost* of authored context
exactly and its *benefit* not at all: instructions change how a model answers, not which
facts are available, so on evidence alone the optimal policy is always to delete the
instruction file (FINDINGS §0.8). The benefit half needs `semrag.eval.compliance`, and the
claim "one admission discipline should govern both origins" is only decidable on the two
together.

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
# The three conditions the unification experiment compares.
#
# `partitioned`  authored context is reserved and inviolable. What a system with separate
#                prompt and retrieved-context tooling does, and the status quo everywhere.
# `unified`      one budget, one ordering, authored context evictable like anything else.
# `typed`        one ADMISSION DISCIPLINE: authored provisions are selected by fit to the
#                need, exactly as retrieved ones are. This is the claim under test - not
#                "share a budget" but "share a policy" - and it is the only condition that
#                can beat both others, because a fixed partition cannot vary by need and a
#                pure score ordering has no notion of what this need requires.
BudgetPolicy = Literal["unified", "partitioned", "typed"]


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
    # What this provision is FOR, as a set of compliance-check names. Empty for retrieved
    # provisions, whose fit is judged on roles instead. This is what lets one admission
    # policy reason about both origins without a special case for either.
    governs: frozenset[str] = frozenset()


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
    need_governs: frozenset[str] = frozenset(),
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

    `typed` admits an authored provision only when what it governs is something this need
    requires (`need_governs`), then orders what survives by score like any other provision.
    An instruction that teaches interval arithmetic is not worth its tokens on a need with
    no derived quantity, and a discipline that cannot express that is not a discipline —
    it is a constant. **This is the operational form of "one admission discipline governs
    both origins", and if it cannot beat `partitioned` and `unified` jointly, the claim is
    unsupported.**

    Truncation stops at the first overflow rather than skipping ahead to smaller
    provisions. That keeps the admitted set a prefix of the consideration order, which is
    what makes the budget curve monotone and therefore readable as a curve.
    """
    window = Window(budget_words=budget_words, policy=policy)
    dispositions: dict[str, LedgerEntry] = {}
    used = 0

    order = list(provisions)
    if policy == "typed":
        # Typed admission runs BEFORE the budget: an authored block that does not serve
        # this need is not competing for tokens, it is simply not a candidate. Recorded as
        # cause="fit" so the ledger distinguishes "not needed" from "could not afford it".
        for p in provisions:
            if p.origin == "authored" and not (p.governs & need_governs):
                dispositions[p.provision_id] = LedgerEntry(
                    p, "demoted", "fit", "governs nothing this need requires"
                )
        order = sorted(
            (p for p in provisions if p.provision_id not in dispositions),
            key=lambda p: -p.score,
        )
    elif policy == "partitioned":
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
