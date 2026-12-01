from importlib.metadata import version

import harnessbridge
from harnessbridge.plugins.registry import installed_harnesses

assert harnessbridge.__version__ == version("harnessbridge")
assert not installed_harnesses()
print(f"harnessbridge {harnessbridge.__version__}: core-only install is ready")
