"""python test.py로 로컬 회귀 검사 실행."""

import unittest
from pathlib import Path

if __name__ == "__main__":
    tests = unittest.defaultTestLoader.discover(str(Path(__file__).parent / "tests"))
    raise SystemExit(
        not unittest.TextTestRunner(verbosity=2).run(tests).wasSuccessful()
    )
