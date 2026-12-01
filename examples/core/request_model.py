import json
from dataclasses import asdict

from harnessbridge import RunRequest

request = RunRequest(prompt="Review this repository.")
print(json.dumps(asdict(request), sort_keys=True))
