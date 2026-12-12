"""데이터, 과거 노트북, 폰트와 로컬 설정을 제외한 배포본."""

import shutil
import tempfile
import zipapp
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from pairy import VERSION

CORE = [
    "__init__.py",
    "__main__.py",
    "cli.py",
    "inputs.py",
    "reports.py",
    "stats.py",
    "demo.py",
    "report.css",
]
WEB = [
    "app.py",
    "requirements.txt",
    "requirements.in",
    "README.md",
    "build.py",
    "pairy/web.py",
    ".streamlit/config.toml",
    "test.py",
    "tests/test_pairy.py",
    "tests/test_app.py",
]


def build(out):
    base = Path(__file__).resolve().parent
    out.mkdir(exist_ok=True)
    cli = out / f"Pairy-{VERSION}.pyz"
    app = out / f"Pairy-{VERSION}-web.zip"
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "pairy"
        folder.mkdir()
        for name in CORE:
            shutil.copyfile(base / "pairy" / name, folder / name)
        (Path(tmp) / "__main__.py").write_text(
            "from pairy.cli import main\nraise SystemExit(main())\n", encoding="utf-8"
        )
        zipapp.create_archive(
            tmp, cli, interpreter="/usr/bin/env python3", compressed=True
        )
    with ZipFile(app, "w", compression=ZIP_DEFLATED) as z:
        for name in [*WEB, *("pairy/" + n for n in CORE)]:
            z.write(base / name, name)
    return cli, app


if __name__ == "__main__":
    print(*build(Path(__file__).resolve().parent / "dist"), sep="\n")
