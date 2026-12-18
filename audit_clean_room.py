"""Clean-Room Public Release Auditor & Test Runner.

Garante que nenhum segredo, caminho pessoal de maquina, IP interno ou termo privado
exista no pacote publico e executa toda a suite de testes unitarios com -B -W error.
"""
from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent

FORBIDDEN_PATTERNS = [
    ("google_api_key", re.compile(r"AIza[0-9A-Za-z_-]{20,}")),
    ("openai_or_openrouter_key", re.compile(r"sk-(?:or-v1-)?[0-9A-Za-z]{20,}")),
    ("github_pat", re.compile(r"ghp_[0-9A-Za-z]{20,}")),
    ("private_key_header", re.compile(r"BEGIN (?:OPENSSH|RSA|EC) PRIVATE KEY")),
    ("hetzner_ip", re.compile(r"2\.28\.130\.110")),
    ("tailscale_host", re.compile(r"tail718e45\.ts\.net")),
    ("windows_user_path", re.compile(r"C:\\\\?Users\\\\?felip", re.IGNORECASE)),
    ("internal_opt_path", re.compile(r"/opt/rizek/")),
    ("private_folder_ref", re.compile(r"\bprivado[/\\]|\bnsfw\b", re.IGNORECASE)),
]


def audit_files() -> list[str]:
    violations: list[str] = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file() or p.name == "audit_clean_room.py" or "__pycache__" in p.parts:
            continue
        if p.suffix.lower() not in {".py", ".md", ".cff", ".txt", ".json", ".tex"} and p.name != "LICENSE":
            continue
        txt = p.read_text(encoding="utf-8", errors="replace")
        for label, rx in FORBIDDEN_PATTERNS:
            if rx.search(txt):
                violations.append(f"{p.relative_to(ROOT)} matched {label}")
    return violations


def run_checks() -> int:
    violations = audit_files()
    if violations:
        print("CLEAN_ROOM_AUDIT_FAIL:")
        for v in violations:
            print("  -", v)
        return 1
    print("CLEAN_ROOM_STATIC_SCAN: PASS (0 violations)")

    py_files = [str(p) for p in sorted(ROOT.rglob("*.py")) if "__pycache__" not in p.parts]
    subprocess.run([sys.executable, "-B", "-W", "error", "-m", "py_compile", *py_files], check=True)
    print(f"PY_COMPILE_PASS: {len(py_files)} files")

    env_path = str(ROOT / "src")
    import os
    env = dict(os.environ)
    env["PYTHONPATH"] = env_path
    res = subprocess.run(
        [sys.executable, "-B", "-W", "error", "-m", "unittest", "discover", "-s", str(ROOT / "tests"), "-v"],
        cwd=str(ROOT),
        env=env,
        check=False,
    )
    return int(res.returncode)


if __name__ == "__main__":
    raise SystemExit(run_checks())
