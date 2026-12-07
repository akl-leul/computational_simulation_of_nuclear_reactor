import re

import radtherm

PEP440 = re.compile(r"^\d+\.\d+\.\d+((a|b|rc)\d+)?(\.post\d+)?(\.dev\d+)?$")


def test_import_package() -> None:
    assert radtherm.__name__ == "radtherm"


def test_version_pep440() -> None:
    assert PEP440.match(radtherm.__version__)
