from pathlib import Path
import sys
import json
from importlib.metadata import version

from transformator import utils


def cli_transformator():
    if "--version" in sys.argv:
        print(f"meemoo-sip-transformator {version('sipin-meemoo-sip-2-transformator')}")
        exit()

    if len(sys.argv) != 2:
        print("Usage: meemoo-sip-transformator PATH\n\nSupported SIP versions: 2.1")
        exit(1)

    path = Path(sys.argv[1])

    data = utils.transform_sip(path)

    print(json.dumps(data))


if __name__ == "__main__":
    cli_transformator()
