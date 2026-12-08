import subprocess
import json
import pytest
from wager import bettors
from wager.warmup import cases, historical_context
from wager.bench import benchmark


@pytest.fixture
def history(tmp_path):
    repo = tmp_path/"repo"
    repo.mkdir()
    def git(*args):
        subprocess.run(["git","-C",str(repo),"-c","user.name=Test","-c","user.email=test@example.invalid",*args],check=True)
    git("init","-q")
    for folder in "abc":
        (repo/folder).mkdir()
        (repo/folder/"file.py").write_text("base")
    git("add",".")
    git("commit","-qm","base")
    (repo/"a/file.py").write_text("changed")
    git("commit","-qam","fix a/file.py failure")
    return repo


async def test_cached_replay(history,tmp_path,offline,monkeypatch):
    repo = history
    result = await benchmark(repo,10,tmp_path/"results")
    assert result["wager"]["markets"]==1
    async def unexpected(**kwargs):
        raise AssertionError("Cache missed")
    monkeypatch.setattr("wager.bettors.completion",unexpected)
    assert await benchmark(repo,10,tmp_path/"results")==result


def test_parent_diff(history):
    options = [dict(id="a"),dict(id="b")]
    diff = historical_context(history,"HEAD^","q",options)["error_diff"]
    assert "base" in diff and "a/file.py" in diff
    assert "c/file.py" not in diff and "fix a/file.py failure" not in diff


async def test_skip_and_continue(history,tmp_path,offline,monkeypatch,capsys):
    def git(*args):
        return subprocess.check_output(["git","-C",str(history),"-c","user.name=T",
            "-c","user.email=test@example.invalid",*args],text=True).strip()
    skipped = git("rev-parse","HEAD")
    (history/"b/file.py").write_text("second change")
    git("commit","-qam","fix later failure")
    original = bettors.predict
    async def flaky(b,question,*args):
        if b["id"]=="generalist-g1" and "later" not in question:
            return None
        return await original(b,question,*args)
    monkeypatch.setattr(bettors,"predict",flaky)
    out = tmp_path/"results"
    report = await benchmark(history,10,out)
    assert report == json.loads((out/"report.json").read_text())
    assert report["skipped_commits"] == [skipped]
    assert all(report[k]["markets"]==1 for k in ("single_generalist","unweighted","wager"))
    assert skipped in capsys.readouterr().err


def test_scoped_mixed_history_and_cli(tmp_path, offline):
    from typer.testing import CliRunner
    from wager.cli import app

    repo = tmp_path / "framework"
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(
            ["git", "-C", str(repo), "-c", "user.name=Test",
             "-c", "user.email=test@example.invalid", *args], text=True
        ).strip()

    def write(path, content):
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)

    git("init", "-q")
    package = "src/fastapi"
    for name in ["dependencies/core.py", "routing.py", "security/auth.py", "__init__.py",
                 "docs/conf.py", ".hidden/tool.py", "assets/icon.svg", "tests/check.py"]:
        write(f"{package}/{name}", "base")
    git("add", ".")
    git("commit", "-qm", "initial framework")
    parent = git("rev-parse", "HEAD")
    # Five eligible source files plus ancillary and out-of-scope changes.
    for name in ["core", "arguments", "cache", "params", "resolver"]:
        write(f"{package}/dependencies/{name}.py", "fix-only content")
    for name in ["tests/test_routing.py", f"{package}/doc/build.py", "src/fastapi_extra/other.py"]:
        write(name, "fix-only content")
    git("add", ".")
    git("commit", "-qm", "fix src/fastapi/dependencies/core.py with tests/test_routing.py")
    first = git("rev-parse", "HEAD")
    write(f"{package}/routing.py", "second change")
    write("tests/test_routing.py", "second test")
    git("commit", "-qam", "fix routing lookup")

    rows = list(cases(repo, 10, package))
    assert [row[4] for row in rows] == ["dependencies", "routing.py"]
    revision, commit, question, choices, winner = rows[0]
    assert (revision, commit) == (parent, first)
    assert choices == ["dependencies", "routing.py", "security"]
    assert all(name not in question for name in [winner, "core.py", "test_routing", "fastapi"])
    assert "routing" not in rows[1][2]
    context = historical_context(repo, revision, question, [{"id": c} for c in choices], package)
    assert "src/fastapi/dependencies/core.py" in context["error_diff"]
    assert "src/fastapi/docs/conf.py" not in context["error_diff"]
    assert "tests/test_routing.py" not in str(context)
    assert list(cases(repo, 10, "src/fastapi/security")) == []

    for i in range(6):
        write(f"{package}/security/file{i}.py", "oversized")
    git("add", ".")
    git("commit", "-qm", "fix oversized case")
    assert list(cases(repo, 10, package)) == rows

    args = ["--repo", str(repo), "--module-root", package]
    runner = CliRunner()
    warmup = runner.invoke(app, ["warmup", *args])
    assert warmup.exit_code == 0, warmup.exception
    assert "Settled 2 historical markets" in warmup.output
    out = tmp_path / "results"
    bench = runner.invoke(app, ["bench", *args, "--out", str(out)])
    assert bench.exit_code == 0, bench.exception
    assert json.loads((out / "report.json").read_text())["wager"]["markets"] == 2


async def test_uniform_log_control_and_shadow_report(history, offline, tmp_path, monkeypatch):
    from wager.math_engine import consensus, score

    predict = bettors.predict
    forecasts = []
    async def varied(bettor, *args):
        bid = await predict(bettor, *args)
        confident = bettor["id"] == "generalist-g1"
        p = .98 if confident else .4
        bid.update(probs={"a": p, "b": (1-p)/2, "c": (1-p)/2},
                   stake_fraction=.2 if confident else .02)
        forecasts.append(bid["probs"])
        return bid

    monkeypatch.setattr(bettors, "predict", varied)
    out = tmp_path / "controls"
    await benchmark(history, 1, out)
    report = json.loads((out / "report.json").read_text())
    assert len(forecasts) == 5
    odds = consensus(forecasts, [1.0]*5, [1.0]*5)[0]
    control = report["unweighted_log_odds"]["mean_brier"]
    assert control == pytest.approx(score(odds, "a")[0])
    assert control != pytest.approx(report["unweighted"]["mean_brier"])
    assert control != pytest.approx(report["wager"]["mean_brier"])
    balances = report["final_bankrolls"]
    assert len(balances) == 5
    assert balances[0]["id"] == "generalist-g1" and balances[0]["bankroll"] > 1000
    assert all(b["status"] == "active" and b["settled_count"] == 1 for b in balances)
    assert report["evolution_events"] == []


def test_file_granularity(history, tmp_path, offline):
    import hashlib
    from typer.testing import CliRunner
    from wager.cli import app

    def git(*args):
        return subprocess.check_output(["git", "-C", str(history), "-c", "user.name=T",
            "-c", "user.email=test@example.invalid", *args], text=True).strip()

    root = history / "pkg"
    paths = ["sql/compiler.py", "expressions.py", "query.py", "sort.ts", "backend.rs", "parser.go"]
    for path in paths + ["__init__.py", "tests/helper.py", "docs/demo.js"]:
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("baseline")
    git("add", ".")
    git("commit", "-qm", "introduce candidates")
    parent = git("rev-parse", "HEAD")
    winner = paths[0]
    (root / winner).write_text("future marker")
    (root / "tests/helper.py").write_text("future tests")
    distractors = sorted(paths[1:], key=lambda p: hashlib.sha256((parent+p).encode()).digest())[:4]
    git("commit", "-qam", f"fix sql/compiler.py compiler and {distractors[0]}")
    (root / "query.py").write_text("changed")
    (root / "expressions.py").write_text("changed")
    git("commit", "-qam", "fix two files")
    row, = cases(history, 10, "pkg", "file")
    assert row[0] == parent and row[4] == winner
    assert row[3] == sorted([winner, *distractors])
    assert row[2].startswith("Which file explains this issue?")
    assert "compiler" not in row[2] and distractors[0] not in row[2]
    context = historical_context(history, parent, row[2], [{"id": f} for f in row[3]], "pkg", "file")
    assert all("pkg/" + f in context["repo_map"] for f in row[3])
    assert "pkg/sql/compiler.py" in context["error_diff"] and "future marker" not in str(context)
    args = ["--repo", str(history), "--module-root", "pkg", "--granularity", "file"]
    runner = CliRunner()
    warm = runner.invoke(app, ["warmup", *args])
    assert warm.exit_code == 0 and "Settled 1" in warm.output
    out = tmp_path / "file-report"
    bench = runner.invoke(app, ["bench", *args, "--out", str(out)])
    assert bench.exit_code == 0, bench.exception
    assert json.loads((out/"report.json").read_text())["wager"]["markets"] == 1
