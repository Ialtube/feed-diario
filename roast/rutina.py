"""Git for the daily edition, without `git stash` and without `git add -A`.

preparar  brings the repository up to date. What a failed run left half done in the generated files is
          copied to .git/rescate/ and set aside; anything the admin has half done is never touched.
publicar  commits only the edition's own files and pushes, merging what the robots pushed meanwhile.
Both stop with a message, and with nothing lost, if something does not fit.
"""
import shutil
import subprocess
import time
from pathlib import Path

from .util import ROOT

GENERATED = ("data/", "docs/")
# inside the generated folders, but written by people
BY_HAND = ("data/ace_league.json", "docs/img/biblioteca/", "data/soloq/buzon_decisiones.json")
CODE = ("roast", "tests", "config.json")


class RutinaError(RuntimeError):
    pass


def git(root, *args, check=True):
    r = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=root, capture_output=True, text=True, encoding="utf-8")
    if check and r.returncode:
        raise RutinaError(f"git {args[0]} falló: {(r.stderr or r.stdout).strip()[-600:]}")
    return r


def _dirty(root):
    """[(status, path)] of everything changed or new, staged or not."""
    raw = git(root, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all").stdout
    return [(x[:2], x[3:]) for x in raw.split("\0") if x]


def _generated(path):
    return path.startswith(GENERATED) and not path.startswith(BY_HAND)


def _sane(root):
    gd = Path(root, git(root, "rev-parse", "--git-dir").stdout.strip())
    if any((gd / x).exists() for x in ("rebase-merge", "rebase-apply", "MERGE_HEAD", "CHERRY_PICK_HEAD")):
        raise RutinaError("hay una mezcla de git a medias en esta carpeta: hay que resolverla a mano antes de seguir")
    branch = git(root, "branch", "--show-current").stdout.strip()
    if branch != "main":
        raise RutinaError(f"la carpeta está en la rama «{branch}», no en main: no toco nada")
    return gd


def _merge(root):
    """Brings origin/main in. If it clashes, everything goes back to how it was."""
    if git(root, "merge", "--ff-only", "origin/main", check=False).returncode == 0:
        return
    r = git(root, "merge", "--no-edit", "origin/main", check=False)
    if r.returncode:
        git(root, "merge", "--abort", check=False)
        raise RutinaError("lo de GitHub choca con lo de esta carpeta. Todo queda como estaba. Detalle: "
                          + (r.stdout + r.stderr).strip()[-600:])


def preparar(root=ROOT, log=print):
    gd = _sane(root)
    git(root, "fetch", "origin", "main")
    dirty = _dirty(root)
    leftovers = [(st, p) for st, p in dirty if _generated(p) and st != "??"]
    if leftovers:
        box = gd / "rescate" / time.strftime("%Y%m%d-%H%M%S")
        for _, p in leftovers:
            if (Path(root) / p).is_file():
                (box / p).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(Path(root) / p, box / p)
        git(root, "restore", "--staged", "--worktree", "--source=HEAD", "--", *[p for _, p in leftovers])
        log(f"Restos de una pasada anterior apartados: {len(leftovers)} archivos, copia en {box}")
    mine = [p for _, p in dirty if not _generated(p) and not p.startswith("ai/edicion-")]
    if mine:
        log("AVISO: cambios sin guardar que no son de la edición; no se tocan ni se publican: " + ", ".join(mine[:12]))
    _merge(root)
    log("Repositorio al día")


def publicar(date, root=ROOT, code=False, dry=False, log=print):
    _sane(root)
    # docs/soloq/ belongs to the SoloQ robot, which rebuilds it every ~10 minutes: publishing it only makes clashes
    git(root, "restore", "--staged", "--worktree", "--source=HEAD", "--", "docs/soloq", check=False)
    wanted = [f"ai/edicion-{date}.json", "data", "docs", "eventos.md", *(CODE if code else ())]
    wanted = [w for w in wanted if (Path(root) / w).exists()]
    files = [p for _, p in _dirty(root) if any(p == w or p.startswith(w + "/") for w in wanted) and not p.startswith("docs/soloq/")]
    if dry:
        log("\n".join(["Se publicaría:"] + files))
        return files
    if files:
        git(root, "add", "--", *files)
        git(root, "commit", "-m", f"Edición IA del {date}", "--", *files)
    for i in range(4):
        git(root, "fetch", "origin", "main")
        _merge(root)
        if git(root, "push", "origin", "HEAD:main", check=False).returncode == 0:
            log(f"Publicado: {git(root, 'rev-parse', '--short', 'HEAD').stdout.strip()}, {len(files)} archivos")
            return files
        time.sleep(3 * i)
    raise RutinaError("GitHub no acepta la subida tras 4 intentos. La edición está guardada en un commit local: repite ai-publicar")
