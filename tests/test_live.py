"""The live test's own parts (tests/live). No scenario runs here: those need a Mac that is thrown away. kitroll itself
does run in some of these tests, with a home folder in tmp_path."""

import importlib.util
import os
import signal
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from zipfile import ZipFile

import machines
import pytest
from git_server import PASSWORD
from machines import TOKEN, Kitroll, Results, Stopped, World, at_a_terminal
from scenarios import Scenario, Skip, every, new_mac

from kitroll.remote import why_not_private


@pytest.fixture
def live(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """The live test's command line. Its folders are in tmp_path, and it takes this computer for a VM that has all it
    needs."""
    spec = importlib.util.spec_from_file_location("live_main", machines.ROOT / "tests/live/__main__.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setattr(machines, "vm_flag", lambda: "1")
    monkeypatch.setattr(module, "prepare", lambda: None)
    monkeypatch.setattr(module, "versions", lambda: ["macOS 0"])
    return module


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[World]:
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    monkeypatch.setattr(machines, "APPS", (tmp_path / "Applications",))
    (tmp_path / "Applications/Viewer.app").mkdir(parents=True)
    made = World(machines.this_checkout())
    yield made
    made.close(keep=True)


def folders(tmp_path: Path) -> list[Path]:
    """The scenarios' folders that are still there."""
    return list(tmp_path.glob("kitroll-live-*"))


@pytest.mark.parametrize("flag", ["0", ""])
def test_it_refuses_a_mac_that_is_no_vm_before_it_changes_anything(
    flag: str, live: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def too_late(*_: object) -> None:
        raise AssertionError("this may only be reached in a VM")

    monkeypatch.setattr(machines, "vm_flag", lambda: flag)
    for name in ("install", "prepare", "World"):
        monkeypatch.setattr(live, name, too_late)
    with pytest.raises(SystemExit, match="nothing was run, since this isn't a Mac in a VM"):
        live.main(["run", "--keep", "--only", "config-files", "--kitroll", "kitroll.whl"])
    assert not folders(tmp_path)


def test_a_computer_that_cant_be_asked_is_no_vm(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(*_: object, **__: object) -> None:
        raise FileNotFoundError

    monkeypatch.setattr(subprocess, "run", missing)
    assert machines.vm_flag() == ""


def test_list_says_what_each_scenario_checks_on_any_computer(
    live: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(machines, "vm_flag", lambda: "0")
    assert live.main(["list"]) == 0
    listed = capsys.readouterr().out
    assert all(scenario.about and f"{scenario.name}\n  {scenario.about}\n" in listed for scenario in every())
    assert "config-files" in listed


def test_a_run_goes_on_after_a_failure_and_reports_every_scenario(
    live: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fails(_: World, results: Results) -> None:
        results.check("a thing", False, "because")

    def breaks(_: World, __: Results) -> None:
        raise ValueError("a bug in the scenario")

    def stops(world: World, _: Results) -> None:
        world.kitroll("save", "--no-confirm")  # this Mac isn't set up

    def skips(_: World, __: Results) -> None:
        raise Skip("nobody is signed in to the App Store")

    def passes(world: World, _: Results) -> None:
        world.kitroll("config")

    runs = {"fails": fails, "breaks": breaks, "stops": stops, "skips": skips, "passes": passes}
    monkeypatch.setattr(live, "every", lambda: [Scenario(name, "", run) for name, run in runs.items()])
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert live.main(["run"]) == 1
    shown = capsys.readouterr().out
    assert "FAIL a thing: because" in shown and "ValueError: a bug in the scenario" in shown
    assert "kitroll save had to work" in shown and "this Mac isn't set up yet" in shown
    rows = [line.split(" | ")[:2] for line in summary.read_text().splitlines() if line.startswith("| ")][1:]
    assert rows == [
        ["| fails", "failed"],
        ["| breaks", "failed"],
        ["| stops", "failed"],
        ["| skips", "skipped: nobody is signed in to the App Store"],
        ["| passes", "passed"],
    ]
    assert summary.read_text() in shown
    assert len(folders(tmp_path)) == 3  # of those that failed

    assert live.main(["run", "--only", "passes", "--only", "skips"]) == 0
    assert "Not run: fails, breaks, stops" in capsys.readouterr().out
    assert len(folders(tmp_path)) == 3
    assert live.main(["run", "--only", "passes", "--keep"]) == 0
    assert len(folders(tmp_path)) == 4
    with pytest.raises(SystemExit):
        live.main(["run", "--only", "passing"])
    assert "there is no scenario passing" in capsys.readouterr().err


def test_a_scenario_that_needs_a_mac_of_its_own_runs_only_when_it_is_named(
    live: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ran: list[str] = []
    scenarios = [
        Scenario("alone", "", lambda world, _: ran.append(world.kitroll("config") and "alone"), alone=True),
        Scenario("one-of-many", "", lambda world, _: ran.append(world.kitroll("config") and "one-of-many")),
    ]
    monkeypatch.setattr(live, "every", lambda: scenarios)
    assert live.main(["run"]) == 0
    assert ran == ["one-of-many"] and "Not run: alone" in capsys.readouterr().out
    assert live.main(["run", "--only", "alone"]) == 0
    assert ran == ["one-of-many", "alone"]
    assert [scenario.name for scenario in every() if scenario.alone] == ["new-mac"]


def test_the_parts_have_every_scenario_that_can_share_a_mac_once(
    live: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ran: list[str] = []

    def scenario(name: str, *, alone: bool = False) -> Scenario:
        return Scenario(name, "", lambda world, _: ran.append(world.kitroll("config") and name), alone=alone)

    names = ["a", "b", "c", "d", "e"]
    monkeypatch.setattr(live, "every", lambda: [scenario("alone", alone=True), *map(scenario, names)])
    assert live.main(["run", "--part", "1/2"]) == 0
    assert ran == ["a", "b"] and "Not run: alone, c, d, e" in capsys.readouterr().out
    assert live.main(["run", "--part", "2/2"]) == 0
    assert ran == names
    for wrong in ("0/2", "3/2", "1", "half"):
        with pytest.raises(SystemExit):
            live.main(["run", "--part", wrong])
        assert f"{wrong} is no part, such as 1/2" in capsys.readouterr().err


def test_homebrew_is_never_taken_away_from_a_real_mac(monkeypatch: pytest.MonkeyPatch) -> None:
    def too_late(*_: object, **__: object) -> None:
        raise AssertionError("this may only be reached in a VM")

    # Stand-ins for all that it uses, since these tests run on real Macs, and in CI in a VM too
    monkeypatch.setattr(machines, "vm_flag", lambda: "0")
    monkeypatch.setattr(new_mac, "urlopen", too_late)
    monkeypatch.setattr(subprocess, "run", too_late)
    with pytest.raises(SystemExit, match="nothing was run, since this isn't a Mac in a VM"):
        new_mac.take_homebrew_away()


def test_the_script_for_a_new_mac_installs_the_kitroll_under_test(tmp_path: Path) -> None:
    ours = (machines.ROOT / "setup.sh").read_text(encoding="utf-8").splitlines()
    tested = new_mac.script(tmp_path / "kitroll.whl").splitlines()
    changed = [line for line, was in zip(tested, ours, strict=True) if line != was]
    assert changed == [f'KITROLL="{tmp_path}/kitroll.whl"']


def test_a_scenario_can_close_the_window_that_something_runs_in(tmp_path: Path) -> None:
    pid = tmp_path / "pid"
    command = ["/bin/sh", "-c", f'sleep 60 & echo shown >&2; echo $! > "{pid}"; wait']
    started = time.monotonic()
    done = at_a_terminal(
        command, "", env=os.environ, cwd=tmp_path, until=lambda: pid.exists() and pid.read_text().endswith("\n")
    )
    assert done.returncode == -signal.SIGHUP and "shown" in done.stderr
    # The one that it started goes too, but the system can take a moment to end it
    with pytest.raises(ProcessLookupError):
        while time.monotonic() - started < 30:
            os.kill(int(pid.read_text()), 0)
            time.sleep(0.05)


def test_what_a_program_left_running_doesnt_hold_up_a_scenario(tmp_path: Path) -> None:
    command = ["/bin/sh", "-c", "echo shown >&2; sleep 60 & exit 4"]
    started = time.monotonic()
    done = at_a_terminal(command, "", env=os.environ, cwd=tmp_path)
    assert done.returncode == 4 and "shown" in done.stderr
    assert time.monotonic() - started < 30


def test_the_last_words_of_a_program_arrive_on_a_busy_mac(tmp_path: Path) -> None:
    def busy() -> bool:
        time.sleep(2)  # macOS keeps what nobody read for about a second after the program is done
        return False

    done = at_a_terminal(["/bin/sh", "-c", "echo shown >&2"], "", env=os.environ, cwd=tmp_path, until=busy)
    assert "shown" in done.stderr


def test_the_settings_repo_is_private_and_git_is_signed_in_to_it(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SSL_CERT_FILE", str(world.server.certificate))
    assert why_not_private(world.url) is None

    def git(*arguments: str, home: Path = world.home) -> int:
        env = world.env | {"HOME": str(home), "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "false"}
        return subprocess.run(["git", *arguments], cwd=tmp_path, env=env, capture_output=True).returncode

    assert git("clone", world.url, "clone") == 0
    (tmp_path / "clone/a").write_text("text\n")
    # More than git sends in one piece
    (tmp_path / "clone/b").write_bytes(os.urandom(3_000_000))
    assert git("-C", "clone", "add", ".") == 0
    who = ("-c", "user.name=somebody", "-c", "user.email=somebody@example.com")
    assert git("-C", "clone", *who, "commit", "--message=by hand") == 0
    assert git("-C", "clone", "push", "origin", "HEAD:main") == 0
    assert world.git("show", "main:a") == b"text\n" and world.commits() == 1

    stranger = tmp_path / "stranger"
    stranger.mkdir()
    trusting = f"[http]\n\tsslCAInfo = {world.server.certificate}\n[credential]\n\thelper =\n"
    (stranger / ".gitconfig").write_text(trusting)
    assert git("ls-remote", world.url, home=stranger) != 0


def checked(world: World, capsys: pytest.CaptureFixture[str]) -> list[str]:
    """What the checks after every scenario find wrong."""
    capsys.readouterr()
    world.after(Results())
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 4
    return [line.removeprefix("FAIL ").partition(":")[0] for line in lines if line.startswith("FAIL ")]


def test_every_scenario_ends_with_checks_that_can_fail(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    assert checked(world, capsys) == ["the kitroll under test is what ran"]  # nothing ran yet
    world.kitroll("config")
    assert checked(world, capsys) == []

    log = next((world.home / ".kitroll/logs").glob("*.log"))
    clean = log.read_text()
    world.write(".zprofile", "short\nexport EDITOR=made-up-editor\n")
    for leaked in (TOKEN, PASSWORD, "EDITOR=made-up-editor"):
        log.write_text(f"{clean}ran something with export {leaked}\n")
        assert checked(world, capsys) == ["no log has a planted secret or a line of a file"]
    log.write_text(clean.replace("INFO kitroll ", "INFO kitroll 9."))
    assert checked(world, capsys) == ["the kitroll under test is what ran"]
    log.write_text(clean)

    # In no commit, but it reached the server
    store = ["git", "-C", str(world.server.repo), "hash-object", "-w", "--stdin"]
    subprocess.run(store, input=f"export TOKEN={TOKEN}\n".encode(), check=True, capture_output=True)
    assert checked(world, capsys) == ["no planted secret is in the settings repo"]


def test_another_mac_has_a_home_folder_of_its_own_and_the_same_settings_repo(world: World) -> None:
    laptop, wiped = world.another("laptop"), world.another(world.name)
    assert len({mac.home for mac in (world, laptop, wiped)}) == 3
    assert laptop.url == world.url and laptop.env["HOME"] == str(laptop.home)
    laptop.write(".zprofile", "export EDITOR=made-up-editor\n")
    assert not (world.home / ".zprofile").exists()

    # Each is signed in, and finds its own folder in the repo
    for mac, text in ((world, "files = []\n"), (laptop, "files = []\n"), (wiped, "files = ['a']\n")):
        clone = mac.home / ".kitroll/repo"
        subprocess.run(["git", "clone", "--quiet", mac.url, str(clone)], env=mac.env, check=True, capture_output=True)
        (clone / "machines" / mac.name).mkdir(parents=True, exist_ok=True)
        (clone / "machines" / mac.name / "kitroll.toml").write_text(text)
        who = ("-c", "user.name=somebody", "-c", "user.email=somebody@example.com")
        for command in (["add", "."], [*who, "commit", "--message=by hand"], ["push", "origin", "HEAD:main"]):
            subprocess.run(["git", "-C", str(clone), *command], env=mac.env, check=True, capture_output=True)
        if mac is laptop:
            assert laptop.tree() == world.tree()
    assert wiped.tree() == world.tree() != laptop.tree()
    assert world.saved("kitroll.toml") == "files = ['a']\n" and laptop.saved("kitroll.toml") == "files = []\n"
    laptop.keep(".zprofile")
    assert (laptop.home / ".kitroll/repo/machines/laptop/kitroll.toml").read_text() == 'files = [".zprofile"]\n'


def test_every_mac_shares_the_rust_of_the_one_it_runs_on(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RUSTUP_HOME", raising=False)
    assert world.another("laptop").env["RUSTUP_HOME"] == str(Path.home() / ".rustup")
    monkeypatch.setenv("RUSTUP_HOME", "/made-up/rustup")
    assert world.another("tablet").env["RUSTUP_HOME"] == "/made-up/rustup"


def test_the_checks_after_a_scenario_cover_every_mac(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    laptop = world.another("laptop")
    world.kitroll("config")
    assert checked(world, capsys) == ["the kitroll under test is what ran"]  # nothing ran on the laptop
    laptop.kitroll("config")
    assert checked(world, capsys) == []
    log = next((laptop.home / ".kitroll/logs").glob("*.log"))
    clean = log.read_text()
    world.write(".zprofile", "export EDITOR=made-up-editor\n")  # on one Mac, and in the log of the other
    for leaked in (TOKEN, "EDITOR=made-up-editor"):
        log.write_text(f"{clean}ran something with export {leaked}\n")
        assert checked(world, capsys) == ["no log has a planted secret or a line of a file"]
    log.write_text(clean.replace("INFO kitroll ", "INFO kitroll 9."))
    assert checked(world, capsys) == ["the kitroll under test is what ran"]


def test_an_app_that_is_gone_fails_a_scenario(world: World, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    world.kitroll("config")
    (tmp_path / "Applications/New.app").mkdir()
    assert checked(world, capsys) == []
    (tmp_path / "Applications/Viewer.app").rmdir()
    assert checked(world, capsys) == ["no app was removed"]


def test_kitroll_has_to_end_the_way_the_scenario_says(world: World) -> None:
    with pytest.raises(Stopped, match="kitroll config had to fail"):
        world.kitroll("config", fails=True)
    world.kitroll("status", fails=True)
    with pytest.raises(Stopped, match="kitroll status had to work"):
        world.status()
    screen = (world.folder / "kitroll.txt").read_text()
    assert screen.count("$ kitroll ") == 3 and "exit 1" in screen


def test_a_scenario_can_answer_what_kitroll_asks_at_the_terminal(world: World, tmp_path: Path) -> None:
    asks = tmp_path / "asks"
    asks.write_text(
        "#!/bin/sh\ntest -t 0 && test -t 2 && ! test -t 1 || exit 3\n"
        'echo "Really? [y/N]" >&2; read answer; echo "$1: $answer"\nread more && exit 4\nexit 0\n'
    )
    asks.chmod(0o755)
    laptop = World(Kitroll(asks, tmp_path, ""))
    try:
        assert laptop.kitroll("restore", typed="no\n") == "restore: no\n"
        assert "Really? [y/N]\n" in (laptop.folder / "kitroll.txt").read_text()
        with pytest.raises(Stopped, match="kitroll restore had to work"):
            laptop.kitroll("restore", typed="no\nand more\n")
        asks.write_text('#!/bin/sh\ntest -t 0 && test -t 1 && test -t 2 || exit 3\necho "for $1"\n')
        assert "for checklist\n" in laptop.kitroll("checklist", typed="", all_on_screen=True)
        assert "for checklist\n" in (laptop.folder / "kitroll.txt").read_text()
    finally:
        laptop.close(keep=False)


def a_wheel(folder: Path, version: str) -> Path:
    """The wheel of a kitroll that only says its version."""
    wheel, about = folder / f"kitroll-{version}-py3-none-any.whl", f"kitroll-{version}.dist-info"
    files = {
        "kitroll/__init__.py": f"def main():\n    print('kitroll {version}')\n",
        f"{about}/METADATA": f"Metadata-Version: 2.1\nName: kitroll\nVersion: {version}\n",
        f"{about}/WHEEL": "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        f"{about}/entry_points.txt": "[console_scripts]\nkitroll = kitroll:main\n",
        f"{about}/RECORD": "",
    }
    with ZipFile(wheel, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return wheel


def test_an_update_takes_the_place_of_the_kitroll_that_was_there(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("UV_OFFLINE", "1")
    old = machines.install_as_tool(str(a_wheel(tmp_path, "9.8")), tmp_path)
    assert old.version == "9.8"
    new = machines.install_as_tool(str(a_wheel(tmp_path, "9.9")), tmp_path)
    assert new.command == old.command and new.version == "9.9"
    assert new.imported_from(dict(os.environ)).resolve().is_relative_to(new.package.resolve())


def test_an_earlier_kitroll_may_run_only_where_the_scenario_says_so(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.kitroll("config")
    log = next((world.home / ".kitroll/logs").glob("*.log"))
    log.with_name("earlier.log").write_text("2026-12-27 12:00:00,000 INFO kitroll 0.0.9, Python 3.14.0\n")
    assert checked(world, capsys) == ["the kitroll under test is what ran"]
    world.earlier = {"0.0.9"}
    assert checked(world, capsys) == []
    log.unlink()  # only the earlier one ran
    assert checked(world, capsys) == ["the kitroll under test is what ran"]


def test_a_wheel_is_tested_in_place_of_this_checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    wheel = a_wheel(tmp_path, "9.9")
    monkeypatch.setenv("UV_OFFLINE", "1")
    kitroll = machines.install(wheel, tmp_path)
    assert kitroll.version == "9.9" and kitroll.about == f"the wheel {wheel.name}"
    env = dict(os.environ)
    assert kitroll.imported_from(env).resolve().is_relative_to(kitroll.package.resolve())
    # An environment that leads to other code is found out
    other = Kitroll(kitroll.command, kitroll.package, "").imported_from(
        env | {"PYTHONPATH": str(machines.ROOT / "src")}
    )
    assert not other.resolve().is_relative_to(kitroll.package.resolve())
    with pytest.raises(SystemExit, match="there is no such wheel"):
        machines.install(tmp_path / "missing.whl", tmp_path)
