"""The settings: their layers, and what is refused."""

from pathlib import Path

import pytest

from kitroll import home as home_folder
from kitroll.errors import SettingsError
from kitroll.home import Home
from kitroll.settings import Settings, Source, has_credentials, load, with_values

URL = "https://example.com/you/my-macs.git"


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def sources(settings: Settings) -> dict[str, Source]:
    return {setting.key: setting.source for setting in settings.all}


def problems(home: Home, environ: dict[str, str] | None = None, config: Path | None = None) -> tuple[str, ...]:
    with pytest.raises(SettingsError) as error:
        load(home, environ or {}, config)
    return error.value.problems


def test_the_home_folder_is_in_the_users_unless_named(tmp_path: Path) -> None:
    assert home_folder.find({}).root == tmp_path / ".kitroll"
    assert home_folder.find({"KITROLL_HOME": ""}).root == tmp_path / ".kitroll"
    assert home_folder.find({"KITROLL_HOME": "/x/y"}).root == Path("/x/y")
    assert home_folder.find({"KITROLL_HOME": "y"}).root == Path.cwd() / "y"


def test_without_a_file_or_variables_no_setting_has_a_value(home: Home) -> None:
    settings = load(home, {})
    assert (settings.file, settings.repo_url, settings.machine_name) == (None, None, None)
    assert sources(settings) == {"repo.url": Source.DEFAULT, "machine.name": Source.DEFAULT}


def test_a_later_layer_wins_one_setting_at_a_time(home: Home) -> None:
    write(home.config, f'[repo]\nurl = "{URL}"\n[machine]\nname = "desktop"\n')
    settings = load(home, {"KITROLL_MACHINE_NAME": "laptop"})
    assert (settings.file, settings.repo_url, settings.machine_name) == (home.config, URL, "laptop")
    assert sources(settings) == {"repo.url": Source.FILE, "machine.name": Source.ENVIRONMENT}


def test_an_empty_variable_counts_as_not_set(home: Home) -> None:
    write(home.config, '[machine]\nname = "desktop"\n')
    settings = load(home, {"KITROLL_MACHINE_NAME": "", "KITROLL_CONFIG": ""})
    assert (settings.machine_name, sources(settings)["machine.name"]) == ("desktop", Source.FILE)


def test_another_settings_file_can_be_named_by_the_option_or_else_the_variable(home: Home, tmp_path: Path) -> None:
    write(home.config, '[machine]\nname = "desktop"\n')
    one, two = (write(tmp_path / name, f'[machine]\nname = "{name}"\n') for name in ("one", "two"))
    assert load(home, {"KITROLL_CONFIG": str(one)}).machine_name == "one"
    settings = load(home, {"KITROLL_CONFIG": str(one)}, two)
    assert (settings.file, settings.machine_name) == (two, "two")


def test_a_named_settings_file_has_to_exist(home: Home, tmp_path: Path) -> None:
    gone = tmp_path / "gone.toml"
    assert problems(home, config=gone) == problems(home, {"KITROLL_CONFIG": str(gone)}) == (f"{gone} doesn't exist",)


def test_what_kitroll_doesnt_know_is_an_error_that_names_it(home: Home) -> None:
    write(home.config, '[repo]\nulr = "x"\n[other.table]\nkey = 1\n')
    known = {"KITROLL_CONFIG": "", "KITROLL_HOME": "x", "KITROLL_DEBUG": "1", "KITROLL_REPO_URL": URL, "PATH": "x"}
    assert problems(home, {**known, "KITROLL_REPO_ULR": "x"}) == (
        f"{home.config}: repo.ulr isn't a setting kitroll knows",
        f"{home.config}: other.table.key isn't a setting kitroll knows",
        "the environment variable KITROLL_REPO_ULR isn't one kitroll knows",
    )


@pytest.mark.parametrize("value", ["5", "true", '["a"]', '{ a = "b" }'])
def test_a_value_that_isnt_text_is_an_error_even_when_a_variable_wins(home: Home, value: str) -> None:
    write(home.config, f"[machine]\nname = {value}\n")
    assert problems(home, {"KITROLL_MACHINE_NAME": "x"}) == (f"{home.config}: machine.name must be text, in quotes",)


def test_a_secret_in_the_repos_url_is_an_error_that_doesnt_show_it(home: Home) -> None:
    (in_variable,) = problems(home, {"KITROLL_REPO_URL": "https://you:5ecret@example.com/m"})
    write(home.config, '[repo]\nurl = "https://5ecret@example.com/m"\n')
    (in_file,) = problems(home)
    assert in_variable.startswith("KITROLL_REPO_URL has a user name, password or token in it")
    assert in_file.startswith(f"{home.config}: repo.url has a user name, password or token in it")
    assert "5ecret" not in in_variable + in_file


@pytest.mark.parametrize(
    ("url", "secret"),
    [
        (URL, False),
        ("git@example.com:you/m.git", False),
        ("ssh://git@example.com/you/m.git", False),
        ("https://example.com/you/m@2.git", False),
        ("/Users/you/m.git", False),
        ("https://token@example.com/m.git", True),
        ("https://you:token@example.com", True),
        ("ssh://git:token@example.com/m.git", True),
        ("https://example.com:8080/you/m@2.git", False),
        ("https://[::1]/you/m@2.git", False),
        ("https://you:made/up@example.com/m.git", True),
        ("https://you:made#up@example.com/m.git", True),
        ("ssh://you:made?up@example.com/m.git", True),
    ],
)
def test_which_urls_can_carry_a_secret(url: str, secret: bool) -> None:
    assert has_credentials(url) is secret


def test_a_file_that_cant_be_read_is_an_error(home: Home) -> None:
    write(home.config, "[repo\n")
    assert problems(home)[0].startswith(f"{home.config} isn't valid TOML: ")
    home.config.write_bytes(b"\xff")
    assert problems(home) == (f"{home.config} isn't UTF-8 text: save it as UTF-8",)
    home.config.unlink()
    home.config.mkdir()
    assert problems(home) == (f"can't read {home.config}: Is a directory",)


def test_the_settings_file_gets_what_it_lacks(home: Home) -> None:
    values = {"repo.url": URL, "machine.name": "desktop"}
    text = with_values(load(home, {}), values)
    assert text is not None and text.startswith("# kitroll's settings on this Mac.")
    write(home.config, text)
    settings = load(home, {})
    assert (settings.repo_url, settings.machine_name) == (URL, "desktop")
    assert with_values(settings, values) is None  # it has them all
    # A value from the environment is gone the next time, so it is written too
    write(home.config, f'# mine\n[repo]\n# this one\nurl = "{URL}"\n')
    text = with_values(load(home, {"KITROLL_MACHINE_NAME": "desktop"}), values)
    assert text == f'# mine\n\n[machine]\nname = "desktop"\n\n[repo]\n# this one\nurl = "{URL}"\n'


def test_a_setting_that_says_something_else_is_never_replaced(home: Home) -> None:
    write(home.config, '[machine]\nname = "laptop"\n')
    settings = load(home, {"KITROLL_REPO_URL": "https://example.com/other.git"})
    with pytest.raises(SettingsError) as error:
        with_values(settings, {"repo.url": URL, "machine.name": "desktop"})
    variable, file = error.value.problems
    assert variable.startswith("KITROLL_REPO_URL is set, to something else")
    assert file.startswith(f"{home.config}: machine.name is set, to something else")
    assert "laptop" not in file and "other" not in variable
