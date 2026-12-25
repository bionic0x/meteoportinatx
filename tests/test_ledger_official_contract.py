"""Guardia de contrato del futuro escritor del ledger oficial en Drive (#257).

`docs/DISENO-LEDGER-DRIVE.md` §3 y §4 fijan requisitos de seguridad para `ledger-official.yml`. Este archivo
los convierte en pruebas ANTES de que el workflow exista, para que no pueda nacer inseguro:

* el prefijo `official-v1` está reservado: solo lo menciona el workflow oficial y su script;
* si el workflow existe, cumple las reglas de `violations()`.

No escribe en Drive, no usa credenciales ni activa nada: lee texto de `.github/` y `scripts/`.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "ledger-official.yml"
RESERVED = "official-v1"
ALLOWED_OWNERS = {".github/workflows/ledger-official.yml", "scripts/ledger_official_cycle.py",
                  "tests/test_ledger_official_contract.py"}
FORBIDDEN_TRIGGERS = ("pull_request", "pull_request_target", "push", "workflow_run", "issue_comment", "issues")
SHA = re.compile(r"^[0-9a-f]{40}$")


def _jobs(text):
    """{nombre: texto del job}, con el texto bajo `jobs:` partido por claves de sangría 2."""
    body = text.split("\njobs:", 1)[1] if "\njobs:" in text else ""
    parts = re.split(r"\n  ([A-Za-z0-9_-]+):\s*\n", "\n" + body)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def _run_blocks(text):
    """Contenido de cada `run:` (una línea o bloque con `|`/`>`)."""
    lines, out, i = text.split("\n"), [], 0
    while i < len(lines):
        m = re.match(r"^(\s*)(?:- )?run:\s*(.*)$", lines[i])
        if not m:
            i += 1
            continue
        indent, rest = len(m.group(1)), m.group(2)
        if rest and rest[0] not in "|>":
            out.append(rest)
            i += 1
            continue
        block = []
        i += 1
        while i < len(lines) and (not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip()) > indent):
            block.append(lines[i])
            i += 1
        out.append("\n".join(block))
    return out


def violations(text):
    """Incumplimientos de los requisitos del escritor del ledger oficial (lista vacía = cumple)."""
    out = []
    on = re.search(r"^on:\s*\n((?:[ \t]+.*\n?|\n)*)", text, re.M)
    on_block = on.group(1) if on else ""
    for trigger in FORBIDDEN_TRIGGERS:
        if re.search(rf"^\s*{trigger}\s*:", on_block, re.M) or re.search(rf"^on:\s*\[?.*\b{trigger}\b", text, re.M):
            out.append(f"disparador prohibido: {trigger}")
    if not re.search(r"^\s*schedule\s*:", on_block, re.M) or not re.search(r"^\s*workflow_dispatch\s*:", on_block, re.M):
        out.append("debe declarar exactamente schedule y workflow_dispatch")
    top = re.split(r"\njobs:", text, maxsplit=1)[0]
    if not re.search(r"^permissions:\s*\n\s+contents:\s*read\s*$", top, re.M):
        out.append("permissions global debe ser contents: read")
    if not (re.search(r"group:\s*ledger-official-writer\b", text) and re.search(r"cancel-in-progress:\s*false", text)):
        out.append("concurrency: grupo ledger-official-writer con cancel-in-progress: false")
    jobs = _jobs(text)
    for name, body in jobs.items():
        if "contents: write" in body and name != "anchor":
            out.append(f"contents: write solo en el job anchor (aparece en {name})")
    write = jobs.get("write")
    if write is None:
        out.append("falta el job write")
    else:
        if not re.search(r"^\s+environment:\s*ledger-official\s*$", write, re.M):
            out.append("el job write necesita environment: ledger-official")
        if "refs/heads/main" not in write:
            out.append("el job write necesita if: github.ref == 'refs/heads/main'")
    for block in _run_blocks(text):
        if "${{" in block:
            out.append("`${{ }}` dentro de run: (pásalo por env:)")
            break
    for use in re.findall(r"^\s*-?\s*uses:\s*(\S+)", text, re.M):
        if not SHA.match(use.split("@", 1)[1] if "@" in use else ""):
            out.append(f"acción sin fijar a SHA: {use}")
    return out


GOOD = """name: Ledger oficial
on:
  schedule:
    - cron: '17 * * * *'
  workflow_dispatch:
permissions:
  contents: read
concurrency:
  group: ledger-official-writer
  cancel-in-progress: false
jobs:
  contract:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@0123456789abcdef0123456789abcdef01234567
      - run: python -m unittest tests.test_ledger_official_contract
  write:
    if: github.ref == 'refs/heads/main'
    environment: ledger-official
    runs-on: ubuntu-latest
    steps:
      - env:
          CICLO: ${{ github.run_id }}
        run: |
          python scripts/ledger_official_cycle.py --ciclo "$CICLO"
  anchor:
    needs: write
    permissions:
      contents: write
    runs-on: ubuntu-latest
    steps:
      - run: echo ancla
"""


class Rules(unittest.TestCase):
    def test_a_compliant_workflow_has_no_violations(self):
        self.assertEqual(violations(GOOD), [])

    def test_each_requirement_is_enforced(self):
        cases = {
            "disparador prohibido: pull_request": GOOD.replace("  workflow_dispatch:", "  workflow_dispatch:\n  pull_request:"),
            "disparador prohibido: push": GOOD.replace("  workflow_dispatch:", "  workflow_dispatch:\n  push:"),
            "permissions global debe ser contents: read": GOOD.replace("permissions:\n  contents: read", "permissions:\n  contents: write"),
            "concurrency": GOOD.replace("cancel-in-progress: false", "cancel-in-progress: true"),
            "contents: write solo en el job anchor": GOOD.replace("    environment: ledger-official", "    permissions:\n      contents: write\n    environment: ledger-official"),
            "environment: ledger-official": GOOD.replace("    environment: ledger-official\n", ""),
            "refs/heads/main": GOOD.replace("    if: github.ref == 'refs/heads/main'\n", ""),
            "`${{ }}` dentro de run:": GOOD.replace('--ciclo "$CICLO"', '--ciclo ${{ github.run_id }}'),
            "acción sin fijar a SHA": GOOD.replace("actions/checkout@0123456789abcdef0123456789abcdef01234567", "actions/checkout@v4"),
            "falta el job write": GOOD.replace("  write:", "  escribir:"),
        }
        for expected, text in cases.items():
            found = violations(text)
            self.assertTrue(any(expected in v for v in found), (expected, found))

    def test_a_single_line_run_with_an_expression_is_detected(self):
        self.assertTrue(any("run:" in v for v in violations(GOOD.replace("      - run: echo ancla", "      - run: echo ${{ github.sha }}"))))

    def test_trigger_in_inline_on_list_is_detected(self):
        self.assertTrue(any("pull_request" in v for v in violations("on: [pull_request, schedule]\n" + GOOD.split("\n", 1)[1].split("permissions:", 1)[0] + "permissions:" + GOOD.split("permissions:", 1)[1])))


class Repository(unittest.TestCase):
    def test_official_prefix_is_reserved(self):
        offenders = []
        for base in (ROOT / ".github", ROOT / "scripts", ROOT / "src", ROOT / "tests"):
            for path in base.rglob("*"):
                if not path.is_file() or path.suffix in (".pyc", ".png", ".zip", ".gz"):
                    continue
                rel = path.relative_to(ROOT).as_posix()
                if rel in ALLOWED_OWNERS or "__pycache__" in rel:
                    continue
                try:
                    if RESERVED in path.read_text(encoding="utf-8", errors="ignore"):
                        offenders.append(rel)
                except OSError:
                    continue
        self.assertEqual(offenders, [], "el prefijo ledger/official-v1 es exclusivo del escritor oficial")

    def test_the_official_workflow_if_present_complies(self):
        if not WORKFLOW.is_file():
            # La guardia se activa sola al crear el workflow; mientras tanto nada puede apuntar a él.
            referencing = [p.name for p in (ROOT / ".github" / "workflows").glob("*.yml")
                           if "ledger-official" in p.read_text(encoding="utf-8")]
            self.assertEqual(referencing, [])
            return
        self.assertEqual(violations(WORKFLOW.read_text(encoding="utf-8")), [])


if __name__ == "__main__":
    unittest.main()
