import subprocess

import pytest

from scripts import lancer


def git(cwd, *args):
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def commit(repo, name, text):
    (repo / name).write_text(text, "utf-8")
    git(repo, "add", name)
    git(repo, "commit", "-m", f"{name} {text}")


@pytest.fixture
def repos(tmp_path, monkeypatch):
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "t")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "t@t")
    remote, local = tmp_path / "remote", tmp_path / "local"
    remote.mkdir()
    git(remote, "init", "-b", "main")
    commit(remote, "a.txt", "v1")
    git(tmp_path, "clone", str(remote), str(local))
    return remote, local


def test_update_merges_when_local_has_its_own_commits(repos):
    remote, local = repos
    commit(local, "b.txt", "local")
    commit(remote, "a.txt", "v2")
    assert lancer.update_code(local)
    assert (local / "a.txt").read_text() == "v2"
    assert (local / "b.txt").read_text() == "local"


def test_conflict_leaves_local_version_untouched(repos):
    remote, local = repos
    commit(local, "a.txt", "local")
    commit(remote, "a.txt", "v2")
    before = git(local, "rev-parse", "HEAD")
    assert not lancer.update_code(local)
    assert (local / "a.txt").read_text() == "local"
    assert git(local, "rev-parse", "HEAD") == before
    assert git(local, "status", "--porcelain") == ""


def test_uncommitted_work_is_kept(repos):
    remote, local = repos
    commit(remote, "a.txt", "v2")
    (local / "a.txt").write_text("en cours", "utf-8")
    assert not lancer.update_code(local)
    assert (local / "a.txt").read_text() == "en cours"


@pytest.fixture
def docs(tmp_path, monkeypatch):
    (tmp_path / "data/raw").mkdir(parents=True)
    (tmp_path / "data/raw/a.md").write_text("un", "utf-8")
    calls = []
    result = {"ok": True}
    monkeypatch.setattr(lancer, "run", lambda *c, cwd: calls.append(c) or result["ok"])
    monkeypatch.setattr(lancer, "on_battery", lambda: False)
    return tmp_path, calls, result


def launch(root):
    lancer.sync_documents(root, lancer.State(root / ".lanceur.json"))


def test_sync_runs_only_when_documents_change(docs):
    root, calls, _ = docs
    launch(root)
    launch(root)
    assert len(calls) == 1
    (root / "data/raw/SEGMENT ASSURANCE").mkdir()
    (root / "data/raw/SEGMENT ASSURANCE/b.md").write_text("deux", "utf-8")
    launch(root)
    assert len(calls) == 2


def test_failed_sync_is_retried(docs):
    root, calls, result = docs
    result["ok"] = False
    launch(root)
    launch(root)
    assert len(calls) == 2


def test_sync_can_be_postponed_on_battery(docs, monkeypatch):
    root, calls, _ = docs
    monkeypatch.setattr(lancer, "on_battery", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: "p")
    launch(root)
    assert calls == []
    monkeypatch.setattr("builtins.input", lambda _: "")
    launch(root)
    assert len(calls) == 1
