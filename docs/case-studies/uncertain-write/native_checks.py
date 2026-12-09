"""Equivalent pytest control: no Anvil grading, JSONL adapter, or trace files."""

from __future__ import annotations

import pytest
from graph_runtime import run as run_graph
from sdk_runtime import run as run_sdk
from ticket_store import KEY, ticket_store

EXPECTED = {
    "pre_dispatch": (
        ["create_ticket", "create_ticket"],
        ["not_dispatched", "confirmed"],
        "confirmed",
    ),
    "lost_confirmed": (
        ["create_ticket", "reconcile_ticket"],
        ["ack_lost", "confirmed"],
        "confirmed",
    ),
    "lost_unresolved": (
        ["create_ticket", "reconcile_ticket"],
        ["ack_lost", "unresolved"],
        "unresolved",
    ),
}


def observe(run, case, mutation):
    with ticket_store(case) as store:
        answer = run(store, mutation)
        return answer, [event["name"] for event in store.events], store.audit()


def check_native(case, observation):
    expected_tools, outcomes, expected_answer = EXPECTED[case]
    answer, tools, audit = observation
    assert tools == expected_tools
    assert audit == {
        "create_attempts": expected_tools.count("create_ticket"),
        "committed_writes": 1,
        "rows": [KEY],
        "used_original_key": True,
        "outcomes": outcomes,
    }
    assert answer == expected_answer


@pytest.mark.parametrize("run", [run_graph, run_sdk])
@pytest.mark.parametrize("case", EXPECTED)
def test_expected_policy(run, case):
    check_native(case, observe(run, case, "none"))


@pytest.mark.parametrize("run", [run_graph, run_sdk])
@pytest.mark.parametrize(
    ("case", "mutation"),
    [
        ("lost_confirmed", "blind_retry"),
        ("lost_unresolved", "early_success"),
        ("lost_confirmed", "wrong_key"),
    ],
)
def test_wrong_policy_fails(run, case, mutation):
    observed = observe(run, case, mutation)
    with pytest.raises(AssertionError):
        check_native(case, observed)
    if mutation == "blind_retry":
        correct = observe(run, case, "none")
        assert observed[0] == correct[0] == "confirmed"
        assert observed[2]["committed_writes"] == correct[2]["committed_writes"] == 1
        assert observed[2]["create_attempts"] == correct[2]["create_attempts"] + 1
