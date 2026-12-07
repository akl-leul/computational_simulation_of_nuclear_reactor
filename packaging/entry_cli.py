"""PyInstaller entry point for the console CLI (``radtherm-cli.exe``)."""

import sys

from radtherm.cli import main

if __name__ == "__main__":
    sys.exit(main())
