"""kitroll: save how a Mac is set up in a private git repo, and set up another Mac from it.

The command line (`kitroll`, in cli.py) is the public interface. The Python API this package exports is internal.
"""

from importlib.metadata import version

__version__ = version("kitroll")

__all__ = ["__version__"]
