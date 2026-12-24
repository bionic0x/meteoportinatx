"""Ejecuta una orden con límite de tiempo y la repite una sola vez, solo si se quedó colgada.

Un error normal (código distinto de 0) no se repite: se devuelve tal cual. Dos cuelgues seguidos devuelven 124.
"""
import argparse
import os
import subprocess
import sys

HUNG = 124


def run(limits, command, say=print):
    for number, limit in enumerate(limits, 1):
        try:
            return subprocess.run(command, timeout=limit).returncode
        except subprocess.TimeoutExpired:
            # subprocess ya ha matado el proceso; lo que dejó en la caché lo aprovecha el siguiente intento.
            say(f"::warning::intento {number} de {len(limits)} sin terminar en {limit} s")
    return HUNG


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first", type=int, required=True)
    parser.add_argument("--second", type=int, required=True)
    parser.add_argument("command", nargs="+")
    a = parser.parse_args()
    if min(a.first, a.second) <= 0:
        parser.error("positive limits required")
    notes = []

    def say(text):
        notes.append(text)
        print(text, flush=True)

    code = run((a.first, a.second), a.command, say)
    if notes and os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            out.write(f"- Descarga colgada: {len(notes)} intento(s) cortado(s); código final {code}\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
