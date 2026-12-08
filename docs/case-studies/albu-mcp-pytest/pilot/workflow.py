"""One real stdio workflow shared by the two test runners."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

# The standalone pilot runs in albu-mcp's pinned environment, not Anvil's.
from mcp import ClientSession, StdioServerParameters  # ty: ignore[unresolved-import]
from mcp.client.stdio import stdio_client  # ty: ignore[unresolved-import]
from PIL import Image  # ty: ignore[unresolved-import]


async def dataset_feedback(root: Path) -> list[dict]:
    image = root / "dataset.png"
    Image.new("RGB", (24, 24), (160, 128, 96)).save(image)
    params = StdioServerParameters(
        command=os.environ.get("ALBU_PYTHON", sys.executable),
        args=[
            "-m",
            "albumentationsx_mcp",
            "--capability-profile",
            "dataset",
            "--allowed-root",
            str(root),
            "--artifact-root",
            str(root / "artifacts"),
        ],
        env={"PYTHONPATH": str(Path(os.environ["ALBU_SRC"]).resolve())},
        cwd=str(root),
    )
    trace: list[dict] = []
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()

        async def call(tool: str, **arguments: object) -> dict:
            response = await session.call_tool(tool, arguments)
            data = response.structuredContent or {}
            error = (
                "; ".join(getattr(item, "text", "") for item in response.content)
                if response.isError
                else None
            )
            trace.append(
                {
                    "type": "tool_call",
                    "tool_name": tool,
                    "arguments": arguments,
                    "result": {"is_error": response.isError, "data": data, "error": error},
                }
            )
            return data

        plan = await call("plan_dataset_onboarding", dataset_path=str(image), max_images=1)
        if plan.get("preview_ready") is not True:
            return trace
        request = plan["preview_request_template"]["request"]
        validation = await call("validate_preview_request", request=request)
        if validation.get("valid") is not True:
            return trace
        preview = await call("render_preview_batch", request=request)
        if not preview.get("run_id"):
            return trace
        await call(
            "record_preview_feedback",
            run_id=preview["run_id"],
            image_index=0,
            variant_index=0,
            feedback_tags=["accepted"],
            accepted=True,
        )
    return trace


if __name__ == "__main__":
    json.load(sys.stdin)
    with tempfile.TemporaryDirectory(prefix="albu-pilot-") as directory:
        for record in asyncio.run(dataset_feedback(Path(directory))):
            sys.stdout.write(json.dumps(record) + "\n")
    sys.stdout.write(
        json.dumps({"type": "final_output", "text": "Dataset feedback workflow finished."}) + "\n"
    )
