import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
CARPETAS_EXCLUIDAS = {
    ".git",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "build",
    "dist",
}
MARCADORES = ("<<<<<<<", "=======", ">>>>>>>")


class HigieneRepositorioTest(unittest.TestCase):
    def test_archivos_python_sin_bom_ni_marcadores_de_conflicto(self):
        problemas = []
        for ruta in RAIZ.rglob("*.py"):
            if any(parte in CARPETAS_EXCLUIDAS for parte in ruta.parts):
                continue
            datos = ruta.read_bytes()
            if datos.startswith(b"\xef\xbb\xbf"):
                problemas.append("{}: BOM UTF-8".format(ruta.relative_to(RAIZ)))
            for numero, linea in enumerate(
                datos.decode("utf-8", errors="replace").splitlines(), 1
            ):
                if linea.startswith(MARCADORES):
                    problemas.append(
                        "{}:{}: marcador de conflicto".format(
                            ruta.relative_to(RAIZ), numero
                        )
                    )

        self.assertEqual([], problemas)


if __name__ == "__main__":
    unittest.main()
