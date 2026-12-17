"""Check expressions extracted from the domain model with an independent specification."""

import argparse
import ast
from pathlib import Path

from z3 import And, Bool, If, Int, Solver, sat


def returned(class_name, method, source):
    cls = next(
        node
        for node in ast.parse(source).body
        if isinstance(node, ast.ClassDef) and node.name == class_name
    )
    func = next(
        node
        for node in cls.body
        if isinstance(node, ast.FunctionDef) and node.name == method
    )
    (expression,) = func.body
    assert isinstance(expression, ast.Return)
    return expression.value


def check(name, domain, implementation, spec):
    solver = Solver()
    solver.add(domain, implementation != spec)
    result = solver.check()
    print(name, result, solver.model() if result == sat else "")
    return result == sat


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("domain", type=Path)
    parser.add_argument("--mutations", action="store_true")
    args = parser.parse_args()
    source = args.domain.read_text()
    pending = Bool("pending")
    now, since = Int("instant"), Int("waiting_since")
    window = 1_800_000_000
    assignments = (
        node for node in ast.parse(source).body if isinstance(node, ast.Assign)
    )
    configured_window = next(
        node.value
        for node in assignments
        if any(
            isinstance(target, ast.Name) and target.id == "CONFIRM_WINDOW"
            for target in node.targets
        )
    )
    # Only integer constants and multiplication are needed to translate the project's setting.
    factors = [configured_window]
    implementation_window = 1
    while factors:
        factor = factors.pop()
        if isinstance(factor, ast.BinOp) and isinstance(factor.op, ast.Mult):
            factors.extend((factor.left, factor.right))
        else:
            assert isinstance(factor, ast.Constant) and type(factor.value) is int
            implementation_window *= factor.value
    expired = returned("Booking", "expired", source)
    assert isinstance(expired, ast.BoolOp) and isinstance(expired.op, ast.And)
    state, comparison = expired.values
    assert ast.unparse(state) == "self.state == BookingState.PENDING"
    assert ast.unparse(comparison.left) == "instant"
    assert [ast.unparse(item) for item in comparison.comparators] == ["self.deadline"]
    assert ast.unparse(returned("Booking", "deadline", source)) == (
        "self.waiting_since + CONFIRM_WINDOW"
    )
    deadline = since + implementation_window
    if isinstance(comparison.ops[0], ast.Gt):
        past = now > deadline
    elif isinstance(comparison.ops[0], ast.GtE):
        past = now >= deadline
    else:
        raise ValueError("Unsupported comparison")
    early = check(
        "confirmation boundary",
        And(now >= since, since >= 0),
        And(pending, past),
        And(pending, now - since >= window + 1),
    )

    total, occupied, repairs = Int("total"), Int("occupied"), Int("repairs")
    remaining = returned("DailyInventory", "remaining", source)
    implementation_text = ast.unparse(remaining)
    if implementation_text == "max(0, self.total - self.repairs - self.occupied)":
        calculated = total - repairs - occupied
    elif implementation_text == "max(0, self.total - self.occupied)":
        calculated = total - occupied
    else:
        raise ValueError("Unsupported inventory expression")
    availability = check(
        "sellable inventory",
        And(total >= 0, occupied >= 0, occupied <= total, repairs >= 0),
        If(calculated < 0, 0, calculated),
        If(total >= occupied + repairs, total - occupied - repairs, 0),
    )
    # Deliberately omit the storage invariant once, then restore it and recheck.
    claim = check(
        "release bound without schema",
        And(total >= 0, occupied > 0),
        occupied - 1 <= total,
        True,
    )
    verified = check(
        "release bound with schema",
        And(total >= 0, occupied > 0, occupied <= total),
        occupied - 1 <= total,
        True,
    )
    assert (early, availability, claim, verified) == (
        args.mutations,
        args.mutations,
        True,
        False,
    )


if __name__ == "__main__":
    main()
