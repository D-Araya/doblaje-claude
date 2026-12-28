"""Pruebas rápidas, sin internet ni Whisper:  python -m unittest discover -s tests"""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

MOTOR = Path(__file__).resolve().parents[1] / "motor"
sys.path.insert(0, str(MOTOR))
sys.dont_write_bytecode = True
import comun  # noqa: E402
import desfases  # noqa: E402
import glosario  # noqa: E402
import preparar  # noqa: E402
import pronunciacion  # noqa: E402
import revisar  # noqa: E402
from doblar import planificar  # noqa: E402


class Claves(unittest.TestCase):
    def claves(self, *rutas):
        with tempfile.TemporaryDirectory() as d:
            c = Path(d).resolve()
            for r in rutas:
                (c / r).parent.mkdir(parents=True, exist_ok=True)
                (c / r).touch()
            return {k: p.relative_to(c).as_posix() for k, p in preparar.asignar_claves(c, preparar.buscar_videos(c)).items()}

    def test_carpetas_numeradas(self):
        r = self.claves("1 - A/1. x.mp4", "1 - A/2. y.mp4", "10 - C/12. z.mp4", "2 - B/3. w.mp4")
        self.assertEqual(list(r), ["S01_L01", "S01_L02", "S02_L03", "S10_L12"])

    def test_punto_en_el_nombre(self):
        r = self.claves("Curso/2.10 b.mp4", "Curso/2.9 a.mp4", "Curso/0.1 i.mp4")
        self.assertEqual(list(r), ["S00_L01", "S02_L09", "S02_L10"])

    def test_sin_numeros_y_repetidos(self):
        self.assertEqual(self.claves("b.mp4", "a.mkv"), {"S01_L01": "a.mkv", "S01_L02": "b.mp4"})
        self.assertEqual(len(self.claves("X/1. a.mp4", "X/1. b.mp4", "Y/1. c.mp4")), 3)

    def test_ignora_lo_propio(self):
        r = self.claves("1 - A/1. x.mp4", "apuntes/videos_es/S01_L01_es.mp4", "descarga/original.mp4")
        self.assertEqual(len(r), 1)


class Nombres(unittest.TestCase):
    def test_nombre_final(self):
        for clave, ruta, bien in (("S01_L01", "1 - A/1 -Intro.mp4", "S01_L01 - Intro.mp4"),
                                  ("S02_L10", "2/10. Using API.mp4", "S02_L10 - Using API.mp4"),
                                  ("S02_L03", "2.3 Tools.mkv", "S02_L03 - Tools.mp4"),
                                  ("S01_L02", "5 errores.mp4", "S01_L02 - 5 errores.mp4"),
                                  ("S01_L04", "4.mp4", "S01_L04 - 4.mp4")):
            self.assertEqual(comun.nombre_final(clave, ruta), bien)


class Ubicacion(unittest.TestCase):
    def test_junto_al_original(self):
        reg, cfg = comun.leer_json, dict(comun.CONFIG)
        comun.leer_json = lambda _: {"S01_L01": {"ruta": "1 - A/1. Intro.mkv"}}
        try:
            comun.CONFIG["junto_al_original"] = True
            self.assertEqual(comun.video_es("S01_L01"), comun.CURSO / "1 - A" / "1. Intro_es.mp4")
            comun.CONFIG["junto_al_original"] = False
            self.assertEqual(comun.video_es("S01_L01"), comun.VIDEOS / "S01_L01 - Intro.mp4")
        finally:
            comun.leer_json = reg
            comun.CONFIG.clear()
            comun.CONFIG.update(cfg)


class Desfases(unittest.TestCase):
    def test_detecta_tramo_corrido(self):
        orig = [{f"o{i % 12}", f"p{i % 7}"} for i in range(84)]
        bien = [{f"e{i % 12}", f"s{i % 7}"} for i in range(84)]
        peso = desfases.aprender(list(zip(orig, bien)))
        self.assertEqual(desfases.buscar(orig, bien, peso), [])
        corrido = bien[:40] + [{"z"}] + bien[40:-1]
        (a, b, d), = desfases.buscar(orig, corrido, peso)
        self.assertEqual((b, d), (83, 1))
        self.assertLessEqual(abs(a - 40), 2)


class Glosario(unittest.TestCase):
    def test_base_valida(self):
        base = json.loads((MOTOR / "glosario_base.json").read_text(encoding="utf-8"))
        for r in base["reglas"]:
            re.compile(r["patron"])
            re.compile(r["esperado"])

    def test_lectura(self):
        self.assertEqual(glosario.para_voz("Usa Docker"), "Usa dóker")
        self.assertIn("punto pi uai", glosario.para_voz("abre main.py"))
        self.assertNotIn("_", glosario.para_voz("llama a generate_password"))
        self.assertEqual(glosario.para_voz("Una frase normal."), "Una frase normal.")

    def test_patron_con_simbolos(self):
        for termino in (".env", "C++", "@tool", "Docker", "pip install"):
            self.assertTrue(re.search(pronunciacion.patron_de(termino), f"usa {termino} aquí"), termino)
        self.assertFalse(re.search(pronunciacion.patron_de("Docker"), "Dockerfile"))


class Montaje(unittest.TestCase):
    SEGS = [{"id": 0, "start": 0.0}, {"id": 1, "start": 4.0}]

    def test_cabe(self):
        plan, prob = planificar(self.SEGS, [3.0, 3.0], 10.0)
        self.assertEqual((prob, [p["tempo"] for p in plan]), ([], [1.0, 1.0]))

    def test_acelera_y_rechaza(self):
        plan, prob = planificar(self.SEGS, [4.5, 3.0], 10.0)
        self.assertFalse(prob)
        self.assertGreater(plan[0]["tempo"], 1.0)
        self.assertTrue(planificar(self.SEGS, [9.0, 3.0], 10.0)[1])


class Revision(unittest.TestCase):
    def test_reconocida(self):
        self.assertTrue(revisar.reconocida("Docker", "abre docker ahora"))
        self.assertFalse(revisar.reconocida("scheduler", "El echadule repetirá la solicitud"))

    def test_tecnicos(self):
        self.assertEqual(revisar.tecnicos("El workflow llama a get_user", "The workflow calls get_user"), ["workflow", "get_user"])


if __name__ == "__main__":
    unittest.main()
