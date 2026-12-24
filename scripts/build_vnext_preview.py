"""Copia el prototipo vNext a una carpeta autocontenida para enseñarlo. No despliega ni publica nada."""
import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build(out):
    if out.exists():
        raise SystemExit(f"ya existe: {out}")
    shutil.copytree(ROOT / "lab/vnext", out, ignore=shutil.ignore_patterns("README.md"))
    shutil.copy(ROOT / "src/public_fetch.js", out)
    page = out / "index.html"
    text = page.read_text(encoding="utf-8")
    if text.count('src="../../src/public_fetch.js"') != 1:
        raise SystemExit("cargador no encontrado en index.html")
    page.write_text(text.replace("../../src/public_fetch.js", "public_fetch.js"), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    build(parser.parse_args().out.resolve())
