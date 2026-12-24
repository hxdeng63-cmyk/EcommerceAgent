"""Run the portable checkpoint and proof replay with a socket deny hook."""
from pathlib import Path
import sys
import tempfile
import unittest


def forbid_network(event, args):
    if event.startswith(("socket.connect", "socket.getaddrinfo", "socket.bind", "socket.sendto")):
        raise RuntimeError("Network is disabled in the C02 offline replay")


def main():
    sys.addaudithook(forbid_network)
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(here))
    with tempfile.TemporaryDirectory(prefix="c02-replay-") as temp:
        previous = tempfile.tempdir
        tempfile.tempdir = temp
        try:
            suite = unittest.defaultTestLoader.discover(str(here), pattern="test_*.py")
            result = unittest.TextTestRunner(verbosity=2).run(suite)
            return 0 if result.wasSuccessful() else 1
        finally:
            tempfile.tempdir = previous


if __name__ == "__main__":
    sys.exit(main())
