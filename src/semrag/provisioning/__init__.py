"""Context Provisioning: the provision record, the ledger, and window assembly.

PREAMBLE §3 and §6.1. This is the CP machinery moved out of the lab notebook and given
the field the notebook hard-coded: `origin`. Until now every provision in every
measurement was stamped `retrieved`, which is why CONTRIBUTIONS §3.4 calls the
unification premise "asserted rather than demonstrated".
"""

from semrag.provisioning.ledger import (
    Authority,
    Disposition,
    LedgerEntry,
    Origin,
    Provision,
    Stability,
    Window,
    assemble,
)
from semrag.provisioning.suppliers import authored_provisions, retrieved_provisions

__all__ = [
    "Authority",
    "Disposition",
    "LedgerEntry",
    "Origin",
    "Provision",
    "Stability",
    "Window",
    "assemble",
    "authored_provisions",
    "retrieved_provisions",
]
