"""Guardia de contrato del futuro escritor del ledger oficial en Drive (#257).

`docs/DISENO-LEDGER-DRIVE.md` §3 y §4 fijan requisitos de seguridad para `ledger-official.yml`. Este archivo
los convierte en pruebas ANTES de que el workflow exista, para que no pueda nacer inseguro:

* el prefijo `official-v1` está reservado: solo lo menciona el workflow oficial y su script;
* si el workflow existe, `violations()` debe devolver una lista vacía.

CI no instala PyYAML, así que `parse()` es un analizador mínimo del subconjunto canónico de YAML de los
workflows de este repositorio. **Falla cerrado**: todo lo que no entiende (tabuladores, CRLF, estilo de
flujo `{}`/`[]`, anclas, claves con comillas, claves duplicadas, sangrías que no sean de 2 espacios,
escalares de varias líneas) es un incumplimiento, no se ignora. No sustituye la revisión de seguridad.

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
SHA_USE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_./-]+)?@[0-9a-f]{40}$")
KEY = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9_.-]*):(?: +(.*))?$")
BLOCK = {"|", ">", "|-", ">-", "|+", ">+"}
REQUIRED_JOBS = ("contract", "write", "anchor")


class Unsupported(ValueError):
    """Sintaxis fuera del subconjunto canónico: se rechaza, no se interpreta."""


class Quoted(str):
    """Escalar con comillas: no es lo mismo que el escalar sin ellas (`'false'` no es el booleano)."""


def _strip_comment(content):
    quote = None
    for i, ch in enumerate(content):
        if quote:
            if quote == '"' and ch == "\\":
                raise Unsupported("secuencia de escape en comillas dobles")
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch == "#" and (i == 0 or content[i - 1] == " "):
            return content[:i].rstrip()
    return content


def _sig(line):
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return None
    indent = len(line) - len(line.lstrip(" "))
    return indent, _strip_comment(line.lstrip(" ").rstrip())


def _unquote(value):
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return Quoted(value[1:-1])
    if value and value[0] in "'\"":
        raise Unsupported(f"comillas sin cerrar: {value[:30]}")
    return value


def _next(lines, i):
    while i < len(lines) and _sig(lines[i]) is None:
        i += 1
    return i


def _parse_node(lines, i, indent):
    i = _next(lines, i)
    if i >= len(lines):
        raise Unsupported("falta un bloque anidado")
    ind, content = _sig(lines[i])
    if ind != indent:
        raise Unsupported(f"línea {i + 1}: sangría {ind}, se esperaba {indent} (solo se admiten saltos de 2)")
    if content == "-" or content.startswith("- "):
        return _parse_seq(lines, i, indent)
    return _parse_map(lines, i, indent)


def _parse_seq(lines, i, indent):
    out = []
    while True:
        i = _next(lines, i)
        if i >= len(lines):
            return out, i
        ind, content = _sig(lines[i])
        if ind < indent:
            return out, i
        if ind != indent or not (content == "-" or content.startswith("- ")):
            raise Unsupported(f"línea {i + 1}: elemento de lista inesperado")
        rest = content[2:].strip()
        if not rest:
            node, i = _parse_node(lines, i + 1, indent + 2)
        elif KEY.match(rest) and not rest.startswith(("'", '"')):
            lines[i] = " " * (indent + 2) + rest
            node, i = _parse_map(lines, i, indent + 2)
        else:
            node, i = _scalar(rest), i + 1
        out.append(node)


def _scalar(value):
    if value[0] in "{[&*!%@`" or value.startswith(("<<", "---")):
        raise Unsupported(f"valor no admitido (flujo, ancla o etiqueta): {value[:30]}")
    return _unquote(value)


def _parse_map(lines, i, indent):
    out = {}
    while True:
        i = _next(lines, i)
        if i >= len(lines):
            return out, i
        ind, content = _sig(lines[i])
        if ind < indent:
            return out, i
        if ind != indent:
            raise Unsupported(f"línea {i + 1}: sangría inesperada")
        if content == "-" or content.startswith("- "):
            raise Unsupported(f"línea {i + 1}: lista donde se esperaba una clave")
        m = KEY.match(content)
        if not m:
            raise Unsupported(f"línea {i + 1}: no es «clave: valor» canónico: {content[:40]}")
        key, value = m.group(1), (m.group(2) or "").strip()
        if key in out:
            raise Unsupported(f"línea {i + 1}: clave duplicada «{key}»")
        i += 1
        if not value:
            j = _next(lines, i)
            if j < len(lines) and _sig(lines[j])[0] > indent:
                out[key], i = _parse_node(lines, j, indent + 2)
            else:
                out[key] = None
        elif value in BLOCK:
            block = []
            while i < len(lines) and (not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip(" ")) > indent):
                block.append(lines[i])
                i += 1
            out[key] = "\n".join(block)          # bruto: incluye comentarios, que Actions SÍ evalúa
        else:
            j = _next(lines, i)
            if j < len(lines) and _sig(lines[j])[0] > indent:
                raise Unsupported(f"línea {i}: escalar de varias líneas en «{key}»")
            out[key] = _scalar(value)


def parse(text):
    bad = next((c for c in text if c != "\n" and not 32 <= ord(c) < 127), None)
    if bad is not None:
        raise Unsupported(f"carácter no ASCII imprimible U+{ord(bad):04X} (CRLF, tabuladores, NEL, U+2028… se rechazan; el workflow oficial es ASCII)")
    lines = text.split("\n")
    if any(line.startswith(("---", "...")) for line in lines):
        raise Unsupported("documentos múltiples")
    node, i = _parse_node(lines, 0, 0)
    if _next(lines, i) < len(lines):
        raise Unsupported("contenido sin consumir")
    if not isinstance(node, dict):
        raise Unsupported("el documento debe ser un mapa")
    return node


def _strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for k, v in node.items():
            yield k
            yield from _strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from _strings(v)


def _branch_condition(value):
    value = (value or "").strip()
    if value.startswith("${{") and value.endswith("}}"):
        value = value[3:-2].strip()
    return value == "github.ref == 'refs/heads/main'"


TOP_KEYS = {"name", "on", "permissions", "concurrency", "jobs"}
JOB_KEYS = {"name", "needs", "if", "environment", "permissions", "runs-on", "timeout-minutes", "steps", "env"}
STEP_KEYS = {"name", "id", "if", "uses", "run", "env", "with", "shell", "working-directory", "timeout-minutes"}
RUNNERS = {"ubuntu-latest", "ubuntu-24.04", "ubuntu-22.04"}
ALLOWED_JOBS = {"contract", "write", "verify", "anchor", "alert"}
NO_SECRETS = ("contract", "anchor", "alert")


def _check_steps(name, job, out):
    steps = job.get("steps")
    if steps is None:
        return
    if not isinstance(steps, list) or not all(isinstance(s, dict) for s in steps):
        out.append(f"{name}: steps debe ser una lista de mapas")
        return
    for step in steps:
        unknown = set(step) - STEP_KEYS
        if unknown:
            out.append(f"{name}: claves de paso no admitidas {sorted(unknown)} (lista blanca; distingue mayúsculas)")
        if "uses" in step and not SHA_USE.match(str(step["uses"])):
            out.append(f"{name}: acción sin fijar a SHA minúsculo de 40 caracteres: {step['uses']}")
        run = step.get("run")
        if run is not None and "${{" in str(run):
            out.append(f"{name}: `${{{{ }}}}` dentro de run: (pásalo por env:)")
        with_ = step.get("with")
        if isinstance(with_, dict) and "${{" in str(with_.get("script", "")):
            out.append(f"{name}: `${{{{ }}}}` dentro de with.script (misma inyección que en run:)")


def violations(text):
    """Incumplimientos de los requisitos del escritor del ledger oficial (lista vacía = cumple)."""
    try:
        doc = parse(text)
    except Unsupported as exc:
        return [f"formato no canónico (falla cerrado): {exc}"]
    out = []
    extra = set(doc) - TOP_KEYS
    if extra:
        out.append(f"claves de primer nivel no admitidas: {sorted(extra)}")
    on = doc.get("on")
    if not isinstance(on, dict) or set(on) != {"schedule", "workflow_dispatch"}:
        out.append(f"on: debe tener exactamente schedule y workflow_dispatch (hay {sorted(on) if isinstance(on, dict) else on!r})")
    if doc.get("permissions") != {"contents": "read"}:
        out.append(f"permissions global debe ser exactamente contents: read (hay {doc.get('permissions')!r})")
    conc = doc.get("concurrency")
    if conc != {"group": "ledger-official-writer", "cancel-in-progress": "false"} or \
            type(conc.get("cancel-in-progress")) is not str or type(conc.get("group")) is not str:
        out.append(f"concurrency debe ser group: ledger-official-writer con cancel-in-progress: false sin comillas (hay {conc!r})")
    jobs = doc.get("jobs")
    if not isinstance(jobs, dict):
        return out + ["falta jobs"]
    for needed in REQUIRED_JOBS:
        if not isinstance(jobs.get(needed), dict):
            out.append(f"falta el job {needed}")
    surplus = set(jobs) - ALLOWED_JOBS
    if surplus:
        out.append(f"jobs no admitidos: {sorted(surplus)} (solo {sorted(ALLOWED_JOBS)})")
    for name, job in jobs.items():
        if not isinstance(job, dict):
            out.append(f"{name}: job inválido")
            continue
        unknown = set(job) - JOB_KEYS
        if unknown:
            out.append(f"{name}: claves de job no admitidas {sorted(unknown)} (sin concurrency, container, services, uses ni secrets; distingue mayúsculas)")
        if "runs-on" in job and job["runs-on"] not in RUNNERS:
            out.append(f"{name}: runs-on debe ser uno de {sorted(RUNNERS)} (nada autoalojado)")
        env_name = job.get("environment")
        if env_name is not None and name != "write" and env_name != "ledger-official-read":
            out.append(f"{name}: solo write puede usar ledger-official (y verify, ledger-official-read)")
        perms = job.get("permissions")
        if perms is not None:
            if not isinstance(perms, dict) or not set(perms) <= {"contents"} or perms.get("contents") not in ("read", "write"):
                out.append(f"{name}: permissions solo puede ser contents: read|write (hay {perms!r})")
            elif perms.get("contents") == "write" and name != "anchor":
                out.append(f"contents: write solo en el job anchor (aparece en {name})")
        _check_steps(name, job, out)
    write = jobs.get("write")
    if isinstance(write, dict):
        if write.get("environment") != "ledger-official" or type(write.get("environment")) is not str:
            out.append("el job write necesita environment: ledger-official (escalar sin comillas)")
        if not _branch_condition(write.get("if")):
            out.append("el job write necesita exactamente if: github.ref == 'refs/heads/main'")
    anchor = jobs.get("anchor")
    if isinstance(anchor, dict):
        if (anchor.get("permissions") or {}).get("contents") != "write":
            out.append("el job anchor debe declarar contents: write")
        if "environment" in anchor:
            out.append("el job anchor no puede tener environment")
        if anchor.get("needs") != "write":
            out.append("el job anchor debe declarar needs: write")
        if not _branch_condition(anchor.get("if")):
            out.append("el job anchor necesita exactamente if: github.ref == 'refs/heads/main' (tiene contents: write)")
        if any("gdrive" in s.lower() for s in _strings(anchor)):
            out.append("el job anchor no puede tocar credenciales de Drive")
    for name in NO_SECRETS:
        if isinstance(jobs.get(name), dict) and any(re.search(r"\bsecrets\b", s, re.I) for s in _strings(jobs[name])):
            out.append(f"el job {name} no puede leer secretos (en ninguna grafía: secrets., secrets[...], toJSON(secrets))")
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
          TOKEN: ${{ secrets.GDRIVE_REFRESH_TOKEN }}
        run: |
          # nota
          python scripts/ledger_official_cycle.py --ciclo "$CICLO"
  anchor:
    needs: write
    if: github.ref == 'refs/heads/main'
    permissions:
      contents: write
    runs-on: ubuntu-latest
    steps:
      - run: echo ancla
"""


def _bad(old, new):
    assert old in GOOD, old
    return GOOD.replace(old, new, 1)


BAD = [
    # disparadores
    ("on: debe tener exactamente", _bad("  workflow_dispatch:", "  workflow_dispatch:\n  pull_request:")),
    ("on: debe tener exactamente", _bad("  workflow_dispatch:", "  workflow_dispatch:\n  workflow_call:")),
    ("on: debe tener exactamente", _bad("  workflow_dispatch:", "  workflow_dispatch:\n  repository_dispatch:")),
    ("on: debe tener exactamente", _bad("  workflow_dispatch:", "  workflow_dispatch:\n  push:")),
    ("formato no canónico", _bad("on:\n  schedule:", "on: [pull_request]\n  schedule:")),
    ("formato no canónico", _bad("  schedule:\n", "  'pull_request':\n  schedule:\n")),
    ("formato no canónico", _bad("on:\n  schedule:\n    - cron: '17 * * * *'\n  workflow_dispatch:", "on: {pull_request: {}}")),
    # permisos
    ("permissions global", _bad("permissions:\n  contents: read", "permissions:\n  contents: write")),
    ("permissions global", _bad("permissions:\n  contents: read", "permissions: write-all")),
    ("permissions global", _bad("permissions:\n  contents: read", "permissions:\n  contents: read\n  id-token: write")),
    ("permissions global", _bad("permissions:\n  contents: read", "permissions:\n  actions: read\n  contents: read")),
    ("contents: write solo en el job anchor", _bad("  write:\n", "  write:\n    permissions:\n      contents: write\n")),
    ("permissions solo puede ser", _bad("  contract:\n", "  contract:\n    permissions: write-all\n")),
    ("permissions solo puede ser", _bad("  contract:\n", "  contract:\n    permissions:\n      id-token: write\n")),
    ("formato no canónico", _bad("  contract:\n", "  contract:\n    permissions:\n      contents:write\n")),
    # concurrencia
    ("concurrency debe ser", _bad("cancel-in-progress: false", "cancel-in-progress: true")),
    ("concurrency debe ser", _bad("group: ledger-official-writer", "group: ledger-official-writer-x")),
    ("concurrency debe ser", _bad("group: ledger-official-writer", "group: ${{ github.ref }}")),
    ("concurrency debe ser", _bad("concurrency:\n  group: ledger-official-writer\n  cancel-in-progress: false\n", "# group: ledger-official-writer\n# cancel-in-progress: false\n")),
    ("claves de job no admitidas", _bad("  contract:\n", "  contract:\n    concurrency:\n      group: x\n      cancel-in-progress: true\n")),
    # job write
    ("exactamente if", _bad("github.ref == 'refs/heads/main'", "github.ref != 'refs/heads/main'")),
    ("exactamente if", _bad("github.ref == 'refs/heads/main'", "github.ref == 'refs/heads/main' || true")),
    ("exactamente if", _bad("    if: github.ref == 'refs/heads/main'\n", "    # if: github.ref == 'refs/heads/main'\n")),
    ("exactamente if", _bad("github.ref == 'refs/heads/main'", "github.ref_name == 'main'")),
    ("environment: ledger-official", _bad("    environment: ledger-official\n", "")),
    ("environment: ledger-official", _bad("    environment: ledger-official\n", "    environment:\n      name: ledger-official\n")),
    ("falta el job write", _bad("  write:", "  escribir:")),
    ("falta el job anchor", _bad("  anchor:", "  ancla:")),
    ("formato no canónico", _bad("  write:\n    if:", "  write:\n    if: x\n    if:")),
    # anchor y contract
    ("anchor debe declarar contents: write", _bad("    permissions:\n      contents: write\n", "")),
    ("anchor no puede tener environment", _bad("  anchor:\n", "  anchor:\n    environment: ledger-official\n")),
    ("anchor no puede tocar credenciales de Drive", _bad("      - run: echo ancla", "      - env:\n          T: x_GDRIVE_x\n        run: echo ancla")),
    ("contract no puede leer secretos", _bad("      - run: python -m unittest", "      - env:\n          T: ${{ secrets.OTRO }}\n        run: python -m unittest")),
    # expresiones y acciones
    ("dentro de run:", _bad('--ciclo "$CICLO"', "--ciclo ${{ github.run_id }}")),
    ("dentro de run:", _bad("      - run: echo ancla", "      - run: echo ${{ github.sha }}")),
    ("dentro de run:", _bad("          # nota", "          # ${{ github.event.issue.title }}")),
    ("dentro de with.script", _bad("      - run: echo ancla", "      - uses: actions/github-script@0123456789abcdef0123456789abcdef01234567\n        with:\n          script: console.log('${{ github.event.issue.title }}')")),
    ("acción sin fijar", _bad("actions/checkout@0123456789abcdef0123456789abcdef01234567", "actions/checkout@v4")),
    ("acción sin fijar", _bad("actions/checkout@0123456789abcdef0123456789abcdef01234567", "actions/checkout@0123456789ABCDEF0123456789ABCDEF01234567")),
    ("acción sin fijar", _bad("actions/checkout@0123456789abcdef0123456789abcdef01234567", "docker://alpine:3")),
    ("acción sin fijar", _bad("actions/checkout@0123456789abcdef0123456789abcdef01234567", "./local-action")),
    ("claves de job no admitidas", _bad("  contract:\n", "  contract:\n    uses: org/repo/.github/workflows/x.yml@main\n")),
    # sintaxis fuera del subconjunto
    ("formato no canónico", GOOD.replace("\n", "\r\n")),
    ("formato no canónico", GOOD.replace("  schedule:", "\tschedule:", 1)),
    ("formato no canónico", GOOD.replace("  ", "    ")),
    ("formato no canónico", _bad("  contract:\n", "  contract: &c\n")),
    ("claves de job no admitidas", _bad("  contract:\n", "  contract:\n    container: alpine\n")),
    # segunda ronda del verificador
    ("secuencia de escape", _bad("      - run: echo ancla", "      - run: \"echo \\\" # ${{ github.event.issue.title }}\"")),
    ("secuencia de escape", _bad("      - run: echo ancla", "      - run: \"echo $\\x7B\\x7B github.event.issue.title }}\"")),
    ("secuencia de escape", _bad("      - run: echo ancla", "      - run: \"echo $\\u007B\\u007B x }}\"")),
    ("no puede leer secretos", _bad("      - run: python -m unittest", "      - env:\n          T: ${{ Secrets.OTRO }}\n        run: python -m unittest")),
    ("no puede leer secretos", _bad("      - run: python -m unittest", "      - env:\n          T: ${{ secrets['OTRO'] }}\n        run: python -m unittest")),
    ("no puede leer secretos", _bad("      - run: python -m unittest", "      - env:\n          T: ${{ toJSON(secrets) }}\n        run: python -m unittest")),
    ("no puede leer secretos", _bad("      - run: echo ancla", "      - env:\n          T: ${{ Secrets.gdrive_token }}\n        run: echo ancla")),
    ("no puede tocar credenciales de Drive", _bad("      - run: echo ancla", "      - env:\n          T: x_gdrive_x\n        run: echo ancla")),
    ("carácter no ASCII", _bad("      - run: echo ancla", "      # c\u2028      - run: echo ${{ github.event.issue.title }}\n      - run: echo ancla")),
    ("carácter no ASCII", _bad("      - run: echo ancla", "      # c\u0085      - run: echo ${{ github.event.issue.title }}\n      - run: echo ancla")),
    ("carácter no ASCII", _bad("environment: ledger-official", "environment: ledger-official\u00a0")),
    ("claves de paso no admitidas", _bad("      - run: echo ancla", "      - Run: echo ${{ github.event.issue.title }}")),
    ("claves de paso no admitidas", _bad("      - run: echo ancla", "      - Uses: actions/checkout@v4")),
    ("claves de job no admitidas", _bad("  contract:\n", "  contract:\n    Permissions: write-all\n")),
    ("claves de job no admitidas", _bad("  contract:\n", "  contract:\n    secrets: inherit\n")),
    ("claves de job no admitidas", _bad("  contract:\n", "  contract:\n    uses: o/r/.github/workflows/x.yml@0123456789abcdef0123456789abcdef01234567\n")),
    ("jobs no admitidos", _bad("jobs:\n", "jobs:\n  extra:\n    environment: ledger-official\n    runs-on: ubuntu-latest\n    steps:\n      - env:\n          T: ${{ secrets.GDRIVE_REFRESH_TOKEN }}\n        run: echo x\n")),
    ("solo write puede usar ledger-official", _bad("  contract:\n", "  contract:\n    environment: ledger-official\n")),
    ("runs-on debe ser", _bad("  write:\n    if: github.ref == 'refs/heads/main'\n    environment: ledger-official\n    runs-on: ubuntu-latest", "  write:\n    if: github.ref == 'refs/heads/main'\n    environment: ledger-official\n    runs-on: self-hosted")),
    ("anchor debe declarar needs: write", _bad("    needs: write\n", "")),
    ("anchor necesita exactamente if", _bad("  anchor:\n    needs: write\n    if: github.ref == 'refs/heads/main'\n", "  anchor:\n    needs: write\n")),
    ("cancel-in-progress: false sin comillas", _bad("cancel-in-progress: false", "cancel-in-progress: 'false'")),
]


class Rules(unittest.TestCase):
    def test_a_compliant_workflow_has_no_violations(self):
        self.assertEqual(violations(GOOD), [])

    def test_every_bypass_is_detected(self):
        for expected, text in BAD:
            found = violations(text)
            self.assertTrue(found, f"pasa sin incumplimientos: {expected!r}")
            self.assertTrue(any(expected.strip() in v for v in found), (expected, found))

    def test_parser_rejects_what_it_does_not_understand(self):
        for text in ("a: [1, 2]\n", "a: {b: 1}\n", "a: &x 1\n", "a: 1\na: 2\n", "'a': 1\n", "a:\n    b: 1\n",
                     "a: 1\n\tb: 2\n", "a: x\n  continued\n", "- a\n", "a: *x\n", "a: !!str x\n", "---\na: 1\n"):
            with self.assertRaises(Unsupported, msg=text):
                parse(text)

    def test_parser_reads_the_canonical_subset(self):
        doc = parse(GOOD)
        self.assertEqual(set(doc["on"]), {"schedule", "workflow_dispatch"})
        self.assertEqual(doc["jobs"]["anchor"]["permissions"], {"contents": "write"})
        self.assertIn("# nota", doc["jobs"]["write"]["steps"][0]["run"])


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
