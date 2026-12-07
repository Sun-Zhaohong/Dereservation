"""Student-proposing DA with sequential and matching-based choices."""

from collections import deque
from dataclasses import dataclass
from itertools import islice

from .model import Outcome
from .policies import Policy, WeightedChoice


class SequentialChoice:
    """Sequential seat assignments with a specified timing for vacancy releases."""

    def __init__(self, market, mode="DA", released=None):
        self.market = market
        self.mode = mode
        self.released = {i: dict((released or {}).get(i, {})) for i in market.institutions}
        self.original_order, self.transfer_order = {}, {}
        self.vacancies = {}
        self.last_released = dict(self.released)
        for i in market.institutions:
            merit = market.base["inst_prefs"][i]
            self.original_order[i] = {
                c: [s for s in market.priorities[i][c] if s in market.original[i][c]]
                for c in market.precedence[i]
            }
            self.transfer_order[i] = {
                c: [s for s in merit if s in market.original[i][c] or s in market.transfers[i][c]]
                for c in market.precedence[i]
                if c in market.reserved and market.transfers[i][c]
            }
            self.vacancies[i] = {
                c: market.quotas[i][c] - self.released[i].get(c, 0)
                for c in self.transfer_order[i]
                if market.quotas[i][c] > self.released[i].get(c, 0)
            }

    def _seat_pass(self, i, applicants, released):
        quotas = self.market.quotas[i]
        original_order = self.original_order[i]
        transfer_order = self.transfer_order[i]
        remaining, assignment, vacancies = set(applicants), {}, {}

        def fill(category, priority, capacity):
            students = list(islice((s for s in priority if s in remaining), capacity))
            remaining.difference_update(students)
            assignment.update(dict.fromkeys(students, category))
            return capacity - len(students)

        if "g" in original_order:
            fill("g", original_order["g"], quotas["g"])
        for c, capacity in released.items():
            fill(c, transfer_order[c], capacity)
        for c, priority in original_order.items():
            if c != "g":
                vacant = fill(c, priority, quotas[c] - released.get(c, 0))
                if vacant and c in transfer_order:
                    vacancies[c] = vacant
        if self.mode == "Forward Transfers":
            for c, capacity in vacancies.items():
                fill(c, transfer_order[c], capacity)
        return assignment, vacancies

    def choose(self, i, applicants):
        released = self.released[i].copy()
        while True:
            # Release queues use the original category order in every pass.
            ordered = {c: released[c] for c in self.transfer_order[i] if c in released}
            assignment, vacancies = self._seat_pass(i, applicants, ordered)
            if self.mode != "BT" or not vacancies:
                break
            for c, capacity in vacancies.items():
                released[c] = released.get(c, 0) + capacity
        self.vacancies[i] = vacancies
        self.last_released[i] = vacancies if self.mode == "Forward Transfers" else released
        return assignment


def deferred_acceptance(market, oracle, engine="incremental"):
    """Run student-proposing DA and retain the actual original-seat labels."""
    held = {i: {} for i in market.institutions}
    next_proposal = dict.fromkeys(market.students, 0)
    free = deque(market.students)
    proposals = 0
    weighted = isinstance(oracle, WeightedChoice)
    while free:
        s = free.popleft()
        prefs = market.base["student_prefs"][s]
        if next_proposal[s] >= len(prefs):
            continue
        i = prefs[next_proposal[s]]
        next_proposal[s] += 1
        proposals += 1
        old = held[i]
        if weighted and engine == "incremental":
            chosen = oracle.update(i, old, s)
        elif weighted:
            chosen = oracle.choose(i, set(old) | {s}, engine=engine)
        else:
            chosen = oracle.choose(i, set(old) | {s})
        held[i] = chosen
        for rejected in market.students:
            if (rejected in old or rejected == s) and rejected not in chosen:
                if next_proposal[rejected] < len(market.base["student_prefs"][rejected]):
                    free.append(rejected)
    diagnostics = {"proposals": proposals, "da_rounds": 1}
    if weighted:
        diagnostics["path_updates"] = oracle.path_updates
    released = ({i: dict(quotas) for i, quotas in oracle.last_released.items()}
                if isinstance(oracle, SequentialChoice) else {})
    matching = {i: [s for s in market.students if s in held[i]] for i in market.institutions}
    return Outcome(matching, held, diagnostics, released)


def multi_run_da(market):
    """Release unused transferable quota between complete DA runs."""
    released = {i: {} for i in market.institutions}
    rounds, proposals = 0, 0
    while True:
        choice = SequentialChoice(market, released=released)
        result = deferred_acceptance(market, choice)
        rounds += 1
        proposals += result.diagnostics["proposals"]
        if not any(choice.vacancies.values()):
            result.diagnostics.update(da_rounds=rounds, proposals=proposals)
            return result
        for i, vacancies in choice.vacancies.items():
            for c, capacity in vacancies.items():
                released[i][c] = released[i].get(c, 0) + capacity


@dataclass(frozen=True)
class Algorithm:
    name: str
    kind: str
    policy: Policy | None = None
    engine: str = "incremental"

    def run(self, market):
        if self.kind == "Multi-run DA":
            return multi_run_da(market)
        return deferred_acceptance(market, self.oracle(market), self.engine)

    def oracle(self, market, outcome=None):
        if self.policy is not None:
            return WeightedChoice(market, self.policy)
        if self.kind == "Smart-Hard Reserves":
            # Feasible cohorts form a transversal matroid. Maximizing the
            # sum of strict merit scores recovers the greedy smart choice.
            return WeightedChoice(market, Policy("Merit"), original_only=True)
        if self.kind == "Multi-run DA":
            released = outcome.released_quotas if outcome is not None else None
            return SequentialChoice(market, released=released)
        if self.kind in {"DA", "BT", "Forward Transfers"}:
            return SequentialChoice(market, self.kind)
        raise ValueError(f"Unknown mechanism: {self.kind}")


def algorithm_suite(regime):
    """The common comparison suite for both market designs."""
    if regime not in {"indian", "overlapping"}:
        raise ValueError("regime must be indian or overlapping")
    names = ("DA", "BT", "Multi-run DA", "Forward Transfers", "Smart-Hard Reserves")
    return ([Algorithm(name, name) for name in names]
            + [Algorithm(name, "weighted", Policy(name)) for name in ("Merit", "RD", "MD")])
