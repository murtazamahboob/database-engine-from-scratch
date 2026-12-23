from dbengine.cli import main
from dbengine.report import run_benchmark, run_demo


def test_demo_is_deterministic():
    assert run_demo() == run_demo()


def test_demo_shows_crash_recovery():
    text = run_demo()
    assert "CRASHES" in text
    assert "get(130) after recovery: None" in text
    assert "get(105) after recovery: None" in text
    assert "The Clockwork Garden" in text
    assert "Ghost Record" not in text.split("Range scan")[1]


def test_benchmark_oracle_checks_pass():
    text = run_benchmark()
    assert "200 lookups match oracle: True" in text
    assert "range scan 50..59 ok: True" in text
    assert "recovered keys match last committed state: True" in text


def test_benchmark_is_deterministic():
    assert run_benchmark() == run_benchmark()


def test_cli_demo_and_benchmark(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["demo"]) == 0
    assert "Database Engine from Scratch" in capsys.readouterr().out
    assert (tmp_path / "outputs" / "demo_report.txt").exists()
    assert main(["benchmark"]) == 0
    assert "benchmark" in capsys.readouterr().out
    assert (tmp_path / "outputs" / "benchmark_report.txt").exists()
