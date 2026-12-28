"""A Mac that the last release set up goes on where it was after an update: this kitroll finds nothing to save or apply
there, saves the next change, and restores what is saved on another Mac.

The last release comes from PyPI, and uv installs this kitroll in its place, as uv tool upgrade does."""

from machines import MAC, Results, World, install_as_tool

from scenarios.several_macs import CHANGED, FIRST, PROFILE, give, nothing_to_do, put_back, saved, set_up_again


def run(world: World, results: Results) -> None:
    with put_back(world):
        check(world, results)


def check(mac: World, results: Results) -> None:
    release = install_as_tool("kitroll>=0.1.0", mac.folder)
    mac.earlier = {release.version}
    print(f"     the last release: {release.version}", flush=True)
    mac.uses(release)
    give(mac, FIRST)
    mac.kitroll("add", mac.url, "--name", MAC, "--no-confirm")
    mac.keep(PROFILE)
    mac.kitroll("save", "--no-confirm")
    results.check("the last release saves a file, a setting and an app", saved(mac) == FIRST, str(saved(mac)))

    mac.uses(install_as_tool(str(mac.source), mac.folder))
    nothing_to_do(mac, "the updated Mac", results)
    give(mac, CHANGED)
    mac.kitroll("save", "--no-confirm")
    results.check("the updated Mac saves its next changes", saved(mac) == CHANGED, str(saved(mac)))
    set_up_again(mac.another(MAC), results)
