"""Common-benchmark adapter for the single tool-using agent baseline.

cd VAIDH_Agentic_AI_Data_230/common
python check.py --output ../../results/common/baseline.json --agent python ../../baseline.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from vaidh.bench.adapter import main  # noqa: E402

if __name__ == "__main__":
    main("baseline")
