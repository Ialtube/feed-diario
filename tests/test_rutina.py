"""The daily routine's git, its last look and the short context."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from roast import contexto, dossier, revision, rutina  # noqa: E402

DAY = "2026-12-17"
QUIET = {"log": lambda *_: None}


def sh(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, encoding="utf-8").stdout


def write(root, path, text):
    f = Path(root) / path
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8", newline="\n")


class RutinaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """GitHub, the PC and the robot are made once and copied for each test (git is slow to start)."""
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(tmp.cleanup)
        cls.base = base = Path(tmp.name)
        sh(base, "init", "-q", "--bare", "-b", "main", "github.git")
        sh(base, "init", "-q", "-b", "main", "pc")
        with open(base / "pc/.git/config", "a", encoding="utf-8") as f:
            f.write('[user]\n\tname = x\n\temail = x@x\n[core]\n\tautocrlf = false\n[gc]\n\tauto = 0\n[remote "origin"]\n'
                    "\turl = ../github.git\n\tfetch = +refs/heads/*:refs/remotes/origin/*\n")
        for p in ("data/a.json", "docs/index.html", "docs/soloq/index.html", "roast/x.py", "agenda.md", "eventos.md"):
            write(base / "pc", p, "uno\n")
        sh(base / "pc", "add", "-A")
        sh(base / "pc", "commit", "-qm", "inicio")
        sh(base / "pc", "push", "-q", "origin", "main")

    def setUp(self):
        here = self.base / self.id().rsplit(".", 1)[-1]
        shutil.copytree(self.base / "github.git", here / "github.git")
        for c in ("pc", "robot"):
            shutil.copytree(self.base / "pc", here / c)
        self.pc, self.robot = here / "pc", here / "robot"

    def robot_push(self, path, text):
        write(self.robot, path, text)
        sh(self.robot, "add", "-A")
        sh(self.robot, "commit", "-qm", "robot")
        sh(self.robot, "push", "-q", "origin", "HEAD:main")

    def read(self, path):
        return (self.pc / path).read_text(encoding="utf-8")

    def test_leftovers_are_rescued_and_the_admins_work_survives(self):
        write(self.pc, "data/a.json", "a medias\n")
        write(self.pc, "agenda.md", "mi agenda\n")
        self.robot_push("data/a.json", "dos\n")
        rutina.preparar(self.pc, **QUIET)
        self.assertEqual(self.read("data/a.json"), "dos\n")
        self.assertEqual(self.read("agenda.md"), "mi agenda\n")
        saved = list((self.pc / ".git" / "rescate").rglob("a.json"))
        self.assertEqual([f.read_text(encoding="utf-8") for f in saved], ["a medias\n"])

    def test_clash_with_the_admins_work_stops_without_touching_it(self):
        write(self.pc, "agenda.md", "mi agenda\n")
        self.robot_push("agenda.md", "otra\n")
        with self.assertRaises(rutina.RutinaError):
            rutina.preparar(self.pc, **QUIET)
        self.assertEqual(self.read("agenda.md"), "mi agenda\n")
        self.assertEqual(sh(self.pc, "stash", "list"), "")

    def test_publishes_only_the_edition(self):
        write(self.pc, f"ai/edicion-{DAY}.json", "{}\n")
        write(self.pc, "docs/index.html", "edición\n")
        write(self.pc, "docs/soloq/index.html", "viejo\n")
        write(self.pc, "roast/x.py", "a medias\n")
        write(self.pc, "notas.txt", "mías\n")
        self.robot_push("docs/soloq/index.html", "clasificación\n")
        rutina.publicar(DAY, self.pc, **QUIET)
        sh(self.robot, "pull", "-q", "origin", "main")
        self.assertEqual((self.robot / "docs/index.html").read_text(encoding="utf-8"), "edición\n")
        self.assertEqual((self.robot / "docs/soloq/index.html").read_text(encoding="utf-8"), "clasificación\n")
        self.assertEqual((self.robot / "roast/x.py").read_text(encoding="utf-8"), "uno\n")
        self.assertFalse((self.robot / "notas.txt").exists())
        self.assertEqual(self.read("roast/x.py"), "a medias\n")

    def test_clash_when_publishing_keeps_the_edition_in_a_commit(self):
        write(self.pc, "docs/index.html", "edición\n")
        self.robot_push("docs/index.html", "robot\n")
        with self.assertRaises(rutina.RutinaError):
            rutina.publicar(DAY, self.pc, **QUIET)
        self.assertEqual(self.read("docs/index.html"), "edición\n")
        self.assertNotIn("<<<<", self.read("docs/index.html"))
        self.assertIn(f"Edición IA del {DAY}", sh(self.pc, "log", "-1", "--format=%s"))

    def test_other_branch_is_left_alone(self):
        sh(self.pc, "checkout", "-q", "-b", "otra")
        with self.assertRaises(rutina.RutinaError):
            rutina.preparar(self.pc, **QUIET)


def edition(body, date=DAY, **extra):
    return {"date": date, "items": [{"headline": "Un titular", "formato": "noticia", "body": body}], **extra}


class RevisionTest(unittest.TestCase):
    AL = {"Wôlf", "Giroroo", "grangalax", "RDV Canyon"}

    def errors(self, body, **extra):
        return revision.revisar(edition(body, **extra), [], self.AL)[0]

    def test_broken_things_are_errors(self):
        self.assertEqual(self.errors("Wôlf perdió. Giroroo también. «No era yo», dijo el lobo."), [])
        for body in ("Wolf perdió.", "Giroro perdió.", "Wôlf perdió porque el", "«Wôlf perdió.",
                     "El director firmó la fórmula de la General.", "Una frase larga que se queda a medias " * 3 + "sin terminar nunca"):
            self.assertTrue(self.errors(body), body)

    def test_repetitions_are_warnings(self):
        col = {"titulo": "Otra", "autor": "Un Súbdito Anónimo", "cuerpo": ["Soy un súbdito de la calle central."]}
        old = edition("Nada.", "2026-12-14", columna=dict(col, titulo="Una"))
        errors, warnings = revision.revisar(edition("Nada más.", columna=col), [old], self.AL)
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 3)          # the phrase, the columnist and the opening

    def test_absolute_claims_about_a_friend_are_pointed_out(self):
        say = lambda body: [w for w in revision.revisar(edition(body), [], self.AL)[1] if "comprueba" in w]
        self.assertEqual(len(say("Giroroo fue el único que no perdió. Nadie se queja.")), 1)
        self.assertEqual(say("Giroroo perdió."), [])

    def test_pictures(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "p.html"
            page.write_text('<img src="ok.png"><img src="no.png"><img src="https://x/y.png">', encoding="utf-8")
            (Path(tmp) / "ok.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            self.assertEqual(revision.imagenes(page, tmp), ["imagen rota en p.html: no.png"])


class ContextoTest(unittest.TestCase):
    def test_the_formula_never_reaches_the_newsroom(self):
        canon = {"elenco": [{"nombre": "El director", "secreto": "Aprobó la fórmula equivocada", "deseo": "Vender"}],
                 "costumbres": [{"fecha": DAY, "texto": "La fórmula de la General"}, {"fecha": DAY, "texto": "Juegan tarde"}]}
        self.assertEqual(contexto.sin_formula(canon), {"elenco": [{"nombre": "El director", "deseo": "Vender"}],
                                                       "costumbres": [{"fecha": DAY, "texto": "Juegan tarde"}]})

    def test_the_race_day_goes_from_seven_to_seven_with_roles(self):
        def g(fin, champ):
            return {"fin": fin, "campeon": champ, "victoria": False, "k": 1, "d": 2, "a": 3, "minutos": 30, "posicion": "BOTTOM"}
        datos = [{"nombre": "Fr4nux", "partidas": [g("2026-12-16 06:59", "Lux"), g("2026-12-16 12:00", "Caitlyn"), g("2026-12-17 07:00", "Zed")],
                  "historial_liga": [["2026-12-15 20:00", "Oro I · 5 LP"], ["2026-12-16 12:05", "Oro II · 80 LP"]]},
                 {"nombre": "Saiko", "partidas": [g("2026-12-10 12:00", "Sona")]}]
        self.assertEqual(contexto._reto_ayer(datos, DAY),
                         ["Fr4nux: 12:00 Caitlyn tirador 1/2/3 derrota 30 min. Liga: Oro I · 5 LP → 12:05 Oro II · 80 LP"])

    def test_the_other_nine_of_a_game(self):
        def p(champ, team, k):
            return {"champ": champ, "pos": "TOP", "team": team, "k": k, "d": 1, "a": 0, "surr": False}
        cast = dossier._cast({"parts": [p("Ornn", 100, 3), p("Vi", 100, 1), p("Teemo", 200, 8)]}, {"champ": "Ornn", "k": 3, "d": 1, "a": 0})
        self.assertEqual((cast["companeros"], cast["rivales"]), ("Vi top 1/1/0", "Teemo top 8/1/0"))


if __name__ == "__main__":
    unittest.main()
