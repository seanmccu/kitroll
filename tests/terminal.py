"""A stand-in for the terminal, for the tests."""

import io
import re


class Terminal(io.StringIO):
    """A terminal that remembers what was written to it. Read from, it is a user who types the given text, and then
    Ctrl+D."""

    def isatty(self) -> bool:
        return True

    def steps(self) -> list[str]:
        """What kitroll showed it was doing, without the time, and each step once."""
        shown = re.findall(r"\rkitroll: ([^\r\n]*)\.\.\. (?:\d+m )?\d+s", self.getvalue())
        return [step for at, step in enumerate(shown) if at == 0 or step != shown[at - 1]]

    def screen(self) -> str:
        """What is left to see: after a \\r, new text goes over the old."""
        lines = []
        for written in self.getvalue().split("\n"):
            line = ""
            for text in written.split("\r"):
                line = text + line[len(text) :]
            lines.append(line.rstrip())
        return "\n".join(lines).rstrip("\n")
