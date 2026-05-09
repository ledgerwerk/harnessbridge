from __future__ import annotations

import json
from collections.abc import Mapping

from harnessbridge.runtime.output_envelopes import envelope


def render_payload_json(payload: Mapping[str, object]) -> str:
    return json.dumps(envelope(payload))
