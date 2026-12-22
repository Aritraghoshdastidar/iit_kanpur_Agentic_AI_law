import json
from concurrent.futures import ThreadPoolExecutor

from vaidh.trace import Tracer


def test_parallel_emits_keep_every_line_valid(tmp_path):
    tr = Tracer(tmp_path / "trace.jsonl")
    payload = "x" * 3000   # long lines make interleaving likely without a lock
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda i: tr.emit("task", f"t{i}", output=payload), range(400)))
    lines = (tmp_path / "trace.jsonl").read_text(encoding="utf-8").splitlines()
    recs = [json.loads(l) for l in lines]
    assert len(recs) == 400
    assert sorted(r["seq"] for r in recs) == list(range(1, 401))


def test_read_all_skips_damaged_line(tmp_path):
    p = tmp_path / "trace.jsonl"
    p.write_text('{"seq": 1, "kind": "a"}\nbroken"}\n{"seq": 2, "kind": "b"}\n', encoding="utf-8")
    tr = Tracer(p)
    recs = tr.read_all()
    assert [r.get("seq") for r in recs[:2]] == [1, 2]
    assert tr.malformed_lines == 1 and recs[-1]["name"] == "trace_malformed_lines"
