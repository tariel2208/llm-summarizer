import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.cost_tracker import CostTracker, estimate_cost_usd  # noqa: E402


def test_estimate_cost_known_model():
    # gemini-2.5-flash-lite: $0.10 / $0.40 per 1M
    cost = estimate_cost_usd("gemini-2.5-flash-lite", 1_000_000, 1_000_000)
    assert abs(cost - 0.50) < 1e-9, cost


def test_estimate_cost_unknown_model_uses_default():
    cost = estimate_cost_usd("some-future-model", 1_000_000, 0)
    assert cost > 0


def test_tracker_writes_log():
    with tempfile.TemporaryDirectory() as tmp:
        tracker = CostTracker(log_dir=tmp)
        record = tracker.record(
            model="gemini-2.5-flash-lite",
            prompt_tokens=100,
            output_tokens=50,
            attempt_count=1,
            style="short",
        )
        assert record.total_tokens == 150
        log_file = Path(tmp) / "usage_log.jsonl"
        assert log_file.exists()
        content = log_file.read_text(encoding="utf-8").strip()
        assert content.count("\n") == 0  # tək sətir
        assert '"model": "gemini-2.5-flash-lite"' in content


if __name__ == "__main__":
    test_estimate_cost_known_model()
    test_estimate_cost_unknown_model_uses_default()
    test_tracker_writes_log()
    print("✅ bütün cost_tracker testləri keçdi")
