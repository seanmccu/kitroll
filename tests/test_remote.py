"""The settings repo's URL, and whether the repo is private. Nothing here uses the network: urlopen is a fake."""

from collections.abc import Callable
from email.message import Message
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.request import Request

import pytest

from kitroll import remote
from kitroll.remote import READABLE, url_problem, why_not_private

URL = "git@github.com:you/my-macs.git"
SECRET = "made-up-5ecret"


class Answer(BytesIO):
    def __init__(self, content_type: str) -> None:
        super().__init__()
        self.status = 200
        self.headers = Message()
        self.headers["Content-Type"] = content_type


def status(code: int) -> HTTPError:
    return HTTPError("https://github.com", code, "", Message(), None)


def answer_with(monkeypatch: pytest.MonkeyPatch, answer: Answer | Exception) -> list[Request]:
    """Give why_not_private this answer. Returns what it asks."""
    asked: list[Request] = []

    def urlopen(request: Request, timeout: float) -> Answer:
        asked.append(request)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(remote, "urlopen", urlopen)
    return asked


@pytest.mark.parametrize(
    ("url", "address"),
    [
        ("https://github.com/you/my-macs.git", "https://github.com/you/my-macs.git"),
        ("https://git.example.com:8443/you/my-macs/", "https://git.example.com:8443/you/my-macs"),
        ("git@github.com:you/my-macs.git", "https://github.com/you/my-macs.git"),
        ("github.com:you/my-macs", "https://github.com/you/my-macs"),
        ("ssh://git@git.example.com:2222/you/my-macs.git", "https://git.example.com/you/my-macs.git"),
        ("ssh://git@[::1]/you/my-macs", "https://[::1]/you/my-macs"),
    ],
)
def test_https_and_ssh_urls_are_taken_and_asked_about_over_https(
    url: str, address: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = answer_with(monkeypatch, status(401))
    assert url_problem(url) is None
    assert why_not_private(url) is None
    assert [request.full_url for request in asked] == [f"{address}/info/refs?service=git-upload-pack"]


@pytest.mark.parametrize(
    "url",
    [
        "",
        "http://github.com/you/my-macs",
        "git://github.com/you/my-macs",
        "file:///srv/my-macs.git",
        "/srv/my-macs.git",
        "C:/my-macs.git",
        "ext::sh -c whoami",
        "https://github.com",
        "https://[github.com/you/my-macs",
        f"https://github.com/you/my-macs?token={SECRET}",
        "git@github.com:you/my-macs\nx",
        f"git@github.com:you/my-macs?{SECRET}",
        "me@example.com@github.com:you/my-macs",
        "@github.com:you/my-macs",
        "--upload-pack=x",
    ],
)
def test_any_other_url_is_refused_and_never_counts_as_private(url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    asked = answer_with(monkeypatch, status(401))
    assert url_problem(url) == "the settings repo's URL has to be an HTTPS or SSH one"
    problem = why_not_private(url)
    assert problem and "can't tell" in problem and SECRET not in problem
    assert not asked


@pytest.mark.parametrize("user", [f"you:{SECRET}@", f"{SECRET}@"])
def test_a_url_with_a_secret_is_refused_without_showing_it(
    user: str, monkeypatch: pytest.MonkeyPatch, logged: Callable[[], str]
) -> None:
    url = f"https://{user}github.com/you/my-macs"
    problem = url_problem(url)
    assert problem and "user name, password or token" in problem and SECRET not in problem
    # Also where the user's own git settings turned the URL into one with a secret
    asked = answer_with(monkeypatch, status(500))
    assert SECRET not in f"{why_not_private(url)}{asked[0].full_url}{logged()}"


def test_a_repo_that_asks_a_stranger_to_sign_in_is_private(
    monkeypatch: pytest.MonkeyPatch, logged: Callable[[], str]
) -> None:
    asked = answer_with(monkeypatch, status(401))
    assert why_not_private(URL) is None
    assert not asked[0].has_header("Authorization")
    assert "GET https://github.com/you/my-macs.git/info/refs: HTTP 401 after " in logged()


def test_a_repo_a_stranger_can_read_is_public(monkeypatch: pytest.MonkeyPatch) -> None:
    answer_with(monkeypatch, Answer(READABLE))
    assert "https://github.com/you/my-macs.git is public" in (why_not_private(URL) or "")


@pytest.mark.parametrize(
    "answer",
    [status(403), status(404), status(500), Answer("text/html"), URLError("no such host"), TimeoutError("timed out")],
)
def test_any_other_answer_doesnt_count_as_private(answer: Answer | Exception, monkeypatch: pytest.MonkeyPatch) -> None:
    answer_with(monkeypatch, answer)
    assert "can't tell" in (why_not_private(URL) or "")
