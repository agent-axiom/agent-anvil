import asyncio

from workflow import dataset_feedback


def test_dataset_feedback(tmp_path):
    trace = asyncio.run(dataset_feedback(tmp_path))
    errors = [
        (event["tool_name"], event["result"]["error"])
        for event in trace
        if event["result"]["is_error"]
    ]
    assert not errors, errors
    assert [event["tool_name"] for event in trace] == [
        "plan_dataset_onboarding",
        "validate_preview_request",
        "render_preview_batch",
        "record_preview_feedback",
    ]
    assert trace[0]["result"]["data"]["preview_ready"] is True
    assert trace[1]["result"]["data"]["valid"] is True
    assert trace[3]["result"]["data"]["accepted"] is True
