"""kitroll save saves the config files listed in kitroll.toml, and kitroll restore brings them back.

One is changed after the save, one deleted, and one can't be run any more. In between, a secret in a listed file has to
stop a save, with the real gitleaks, also if the user has a config of their own for it. At the end, one is taken off the
list, and links lead to files that kitroll doesn't take."""

from machines import MAC, TOKEN, Results, World

PROFILE, SETTINGS, SCRIPT = ".zprofile", "Library/Application Support/Example/settings.json", "bin/hello"
SAVED = {
    PROFILE: "export EDITOR=made-up-editor\n",
    SETTINGS: '{"theme": "made-up-theme"}\n',
    SCRIPT: "#!/bin/sh\necho 'hello from a made-up script'\n",
}
CHANGED = "export EDITOR=another-made-up-editor\n"


def run(world: World, results: Results) -> None:
    for name, text in SAVED.items():
        world.write(name, text)
    script = world.home / SCRIPT
    script.chmod(0o755)

    world.kitroll("add", world.url, "--name", MAC, "--no-confirm")
    world.keep(*SAVED)
    world.kitroll("save", "--no-confirm")
    saved = {name: world.saved(f"files/{name}") for name in SAVED}
    results.check("a save puts the listed files in the settings repo", saved == SAVED)

    commits = world.commits()
    world.write(PROFILE, f"export TOKEN={TOKEN}\n")
    world.kitroll("save", "--no-confirm", fails=True)
    results.check("a secret in a listed file stops a save", world.commits() == commits)
    rules = world.write(".gitleaks.toml", "[[rules]]\nid = 'made-up'\nregex = 'nothing-like-it'\n")
    world.env["GITLEAKS_CONFIG"] = str(rules)
    world.kitroll("save", "--no-confirm", fails=True)
    results.check("also with the user's own config for gitleaks", world.commits() == commits)
    del world.env["GITLEAKS_CONFIG"]

    world.write(PROFILE, CHANGED)
    (world.home / SETTINGS).unlink()
    script.chmod(0o644)
    world.kitroll("restore", "--no-confirm")
    texts = {name: path.read_text() for name in SAVED if (path := world.home / name).exists()}
    results.check("a restore brings back a changed and a deleted file", texts == SAVED)
    results.check("a restore makes a script one that can be run again", script.stat().st_mode & 0o777 == 0o755)
    backups = sorted((world.home / ".kitroll/backup").glob("*/files/*"))
    kept = [path.read_text() for path in backups if path.name == PROFILE]
    results.check("a restore keeps what it replaced", kept == [CHANGED])

    world.kitroll("save", "--no-confirm")
    world.kitroll("restore", "--no-confirm")
    status = world.status()
    nothing = not status["to_save"] and not status["waiting"] and world.commits() == commits
    nothing = nothing and sorted((world.home / ".kitroll/backup").glob("*/files/*")) == backups
    results.check("a second save and restore find nothing to do", nothing)

    unlisted(world, results)
    links(world, results)


def unlisted(world: World, results: Results) -> None:
    world.keep(SETTINGS, SCRIPT)
    world.write(PROFILE, CHANGED)
    world.kitroll("restore", "--no-confirm")
    text = (world.home / PROFILE).read_text()
    results.check("a restore leaves a file that was taken off the list", text == CHANGED, text)
    world.kitroll("save", "--no-confirm")
    results.check("and the next save takes it out of the settings repo", not world.saved(f"files/{PROFILE}"))


def links(world: World, results: Results) -> None:
    commits = world.commits()
    world.write(".netrc", "machine example.com login made-up password made-up-password\n")
    (world.home / "netrc").symlink_to(".netrc")
    world.keep(SETTINGS, SCRIPT, "netrc")
    world.kitroll("save", "--no-confirm", fails=True)
    results.check("a link to a file that kitroll never takes stops a save", world.commits() == commits)

    world.keep(SETTINGS, SCRIPT)
    script = world.home / SCRIPT
    script.unlink()
    script.symlink_to(world.home / f".kitroll/repo/machines/{MAC}/files/{SCRIPT}")
    edited = "#!/bin/sh\necho 'an edit through a made-up link'\n"
    world.write(SCRIPT, edited)
    world.kitroll("save", "--no-confirm", fails=True)
    results.check("a save doesn't undo an edit through a link into the clone", script.read_text() == edited)
