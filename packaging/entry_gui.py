"""PyInstaller entry point for the windowed GUI (``RADTHERM.exe``)."""

import sys

from radtherm.app import main

if __name__ == "__main__":
    sys.exit(main())
