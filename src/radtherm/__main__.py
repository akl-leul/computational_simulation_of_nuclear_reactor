"""Allow ``python -m radtherm``."""

import sys

from radtherm.cli import main

if __name__ == "__main__":
    sys.exit(main())
