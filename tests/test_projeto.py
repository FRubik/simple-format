import re
import shutil
import subprocess
import tomllib
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


class TestProjeto(unittest.TestCase):
    def test_pyproject(self):
        dados = tomllib.loads((RAIZ / "pyproject.toml").read_text())
        proj = dados["project"]
        self.assertEqual(proj["name"], "simple-format")
        self.assertEqual(proj["gui-scripts"]["simple-format"], "simple_format.app:main")
        self.assertTrue((RAIZ / proj["readme"]).exists())
        self.assertTrue((RAIZ / "LICENSE").exists())

    def test_links_locais_dos_readmes(self):
        for nome in ("README.md", "README.pt-BR.md"):
            texto = (RAIZ / nome).read_text()
            for alvo in re.findall(r"\]\(([^)#]+)\)", texto):
                if not alvo.startswith(("http://", "https://")):
                    self.assertTrue((RAIZ / alvo).exists(), f"{nome}: link quebrado {alvo}")


def _ruff():
    if shutil.which("ruff"):
        return ["ruff"]
    if shutil.which("uvx"):
        return ["uvx", "--quiet", "ruff"]
    return None


@unittest.skipUnless(_ruff(), "nem ruff nem uvx instalados")
class TestRuff(unittest.TestCase):
    def rodar(self, *args):
        r = subprocess.run([*_ruff(), *args], cwd=RAIZ, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_lint(self):
        self.rodar("check", ".")

    def test_formatacao(self):
        self.rodar("format", "--check", ".")
