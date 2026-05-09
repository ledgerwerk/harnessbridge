from __future__ import annotations

import json

from harnessbridge.models import RunStreamItem
from harnessbridge.runtime.output_envelopes import envelope
from harnessbridge.utils import result_to_dict


def render_jsonl_item(item: RunStreamItem) -> str:
    payload: dict[str, object] = {
        "ts": item.timestamp.isoformat(),
        "kind": item.kind,
    }
    if item.kind in {"stdout", "stderr"}:
        payload["text"] = item.text
    elif item.kind == "event":
        payload["event"] = item.event
        if item.raw_line is not None:
            payload["raw_line"] = item.raw_line
    elif item.kind == "state":
        payload["state"] = item.state
    elif item.kind == "result":
        payload["result"] = (
            result_to_dict(item.result) if item.result is not None else None
        )
    return json.dumps(envelope(payload))


def render_error_payload(message: str) -> str:
    return json.dumps(envelope({"kind": "error", "error": {"message": message}}))
