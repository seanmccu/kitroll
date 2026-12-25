"""kitroll save saves the config files listed in kitroll.toml, and kitroll apply brings them back.

One is changed after the save, one deleted, and one can't be run any more. In between, a secret in a listed file has to
stop a save, with the real gitleaks."""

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

    world.kitroll("add-mac", world.url, "--name", MAC, "--no-confirm")
    world.keep(*SAVED)
    world.kitroll("save", "--no-confirm")
    saved = {name: world.saved(f"files/{name}") for name in SAVED}
    results.check("a save puts the listed files in the settings repo", saved == SAVED)

    commits = world.commits()
    world.write(PROFILE, f"export TOKEN={TOKEN}\n")
    world.kitroll("save", "--no-confirm", fails=True)
    results.check("a secret in a listed file stops a save", world.commits() == commits)

    world.write(PROFILE, CHANGED)
    (world.home / SETTINGS).unlink()
    script.chmod(0o644)
    world.kitroll("apply", "--no-confirm")
    texts = {name: path.read_text() for name in SAVED if (path := world.home / name).exists()}
    results.check("an apply brings back a changed and a deleted file", texts == SAVED)
    results.check("an apply makes a script one that can be run again", script.stat().st_mode & 0o777 == 0o755)
    backups = sorted((world.home / ".kitroll/backup").glob("*/files/*"))
    kept = [path.read_text() for path in backups if path.name == PROFILE]
    results.check("an apply keeps what it replaced", kept == [CHANGED])

    world.kitroll("save", "--no-confirm")
    world.kitroll("apply", "--no-confirm")
    status = world.status()
    nothing = not status["to_save"] and not status["waiting"] and world.commits() == commits
    nothing = nothing and sorted((world.home / ".kitroll/backup").glob("*/files/*")) == backups
    results.check("a second save and apply find nothing to do", nothing)
