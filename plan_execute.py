"""Common-benchmark adapter: plan_execute orchestrator. Usage as baseline.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from vaidh.bench.adapter import main  # noqa: E402

if __name__ == "__main__":
    main("plan_execute")
