"""The last look before publishing: what the validator (roast/ai.py) does not check.

`python -m roast ai-revisar ai/edicion-FECHA.json` prints:
  ERROR  broken: a misspelt name, a cut text, a missing picture, a mention of the General's formula,
         a page that does not fit on a phone. `ai-publicar` refuses to publish with any of these.
  AVISO  repeated from the last days: read it and decide.
It also leaves ai/captura-FECHA.png, the front page on a phone.
"""
import html
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

from .util import ROOT

FORMULA = re.compile(r"f[óo]rmula[^.\n]{0,60}(General|vergüenza)|(General|vergüenza)[^.\n]{0,60}f[óo]rmula|"
                     r"(cambi|firm|aprob)\w*[^.\n]{0,25}f[óo]rmula|f[óo]rmula (nueva|equivocada|antigua)", re.I)
LOOSE_END = re.compile(r"(?:[,;(—-]|\b(?:de|del|la|el|los|las|un|y|o|que|con|por|para|a|al|se|su|sus|sin))$", re.I)
NO_STOP = {"telegrama", "anuncio por palabras", "ranking", "esquela"}
ABSOLUTE = re.compile(r"[^.;!?\n]*\b(?:(?:el|la) únic[oa]|nadie|ningún|ninguno|nunca|(?:la )?primera vez|más que nadie|"
                      r"(?:la|el) (?:mejor|peor) \w+ (?:del|en todo el) día|semanas)\b[^.;!?\n]*", re.I)
REPEAT_WORDS = 6
# words that make a run of six common without making it a joke told twice
COMMON = set("""a al ante con contra de del desde el en entre es esta este esto fue ha hasta la las le lo los más me mi muy ni no
o para pero por que se si sin sobre su sus también tan un una uno y ya ayer hoy día días noche mañana tarde media equipo partida
partidas cuenta reto dos tres cuatro cinco seis siete ocho nueve diez once doce minutos primera primer grupo moneda barón""".split())
DAYS = 7
BROWSERS = (r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")
PHONE = (390, 2600)


def _plain(text):
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def textos(e):
    """(where, format, text) of everything the newsroom signs, in an edition or in its ai/ file."""
    for i, p in enumerate(e.get("items") or e.get("piezas") or []):
        w = f"pieza {i + 1} «{(p.get('headline') or '')[:40]}»"
        yield w + " titular", "titular", p.get("headline") or ""
        yield w + " entradilla", "titular", p.get("subtitulo") or ""
        yield w, p.get("formato") or "", p.get("body") or ""
        yield w + " pie", "titular", p.get("pie") or ""
    col, gac, jur = e.get("columna") or {}, e.get("gaceta") or {}, e.get("jurado") or {}
    yield "columna titular", "titular", col.get("titulo") or ""
    yield "columna", "", "\n\n".join(col.get("cuerpo") or [])
    yield "Gaceta titular", "titular", gac.get("titular") or ""
    yield "Gaceta", "", gac.get("cuerpo") or ""
    yield "jurado", "titular", " · ".join([jur.get("pregunta") or "", *(jur.get("opciones") or [])])
    yield "veredicto", "", e.get("jurado_veredicto") or ""
    yield "frase", "titular", e.get("frase") or ""
    for k in ("tiempo", "horoscopo", "manana", "promesas"):
        for x in e.get(k) or []:
            yield k, "", x["texto"] if isinstance(x, dict) else x


def nombres(e, aliases, allowed=()):
    """Names one or two letters away from a friend's: «Wolf», «Giroro»."""
    out, ok = [], {_plain(x) for x in allowed}
    single = [a for a in aliases if " " not in a]
    for where, _, text in textos(e):
        for w in set(re.findall(r"[^\W_]{4,}", text)):
            if w.lower() in {a.lower() for a in single}:
                continue
            for a in single:
                p, q = _plain(w), _plain(a)
                near = p == q or (len(q) >= 7 and p not in ok and abs(len(p) - len(q)) <= 2
                                  and SequenceMatcher(None, p, q).ratio() >= 0.88)
                if near:
                    out.append(f"{where}: «{w}» se escribe «{a}»")
                    break
    return out


def minusculas(e, aliases):
    """A friend's name with other capitals: fine if it is a reader's nick, a slip otherwise."""
    single = {a.lower(): a for a in aliases if " " not in a}
    return [f"{where}: «{w}» suele ir «{single[w.lower()]}»" for where, _, text in textos(e)
            for w in sorted(set(re.findall(r"[^\W_]{4,}", text)))
            if w.lower() in single and w != single[w.lower()] and not w.isupper()]


def cortados(e):
    out = []
    for where, fmt, text in textos(e):
        if fmt == "titular":
            if LOOSE_END.search(text.strip()):
                out.append(f"{where}: parece cortado: «…{text.strip()[-40:]}»")
            continue
        for p in (x.strip() for x in text.split("\n\n")):
            closed = p[-1:] in ".!?…»\")”:" or p[-2:] in ("️",) or not p
            if p and (LOOSE_END.search(p) or not closed and len(p) > 80 and fmt not in NO_STOP and not p.isupper()):
                out.append(f"{where}: el párrafo no termina: «…{p[-50:]}»")
        if text.count("«") != text.count("»"):
            out.append(f"{where}: comillas «» sin cerrar")
    return out


def formula(e):
    return [f"{w}: habla de la fórmula de la General («…{m.group(0)[:60]}…»): el editor no quiere que se comente"
            for w, _, t in textos(e) for m in [FORMULA.search(t)] if m]


def absolutos(e, aliases):
    """«El único», «nunca», «la primera vez» about a friend: where the newsroom gets its facts wrong most often."""
    return [f"{where}: comprueba el dato: «{m.group(0).strip()[:140]}»" for where, _, t in textos(e) for m in ABSOLUTE.finditer(t)
            if any(a in m.group(0) for a in aliases)]


def _grams(text, n=REPEAT_WORDS):
    words = re.findall(r"[^\W_]+", text.lower())
    return [" ".join(words[i:i + n]) for i in range(len(words) - n + 1)]


def _own(gram):
    return len(set(gram.split()) - COMMON) >= 3


def repetidos(e, previous):
    """Runs of six words, column openings and columnists already used in the last days."""
    seen = {}
    for old in previous[-DAYS:]:
        for _, _, t in textos(old):
            for g in _grams(t):
                seen[g] = old["date"]
    out = []
    for where, _, t in textos(e):
        hits = [g for g in _grams(t) if g in seen and _own(g)]
        if hits and where != "promesas":
            out.append(f"{where}: «{hits[0]}» ya salió el {seen[hits[0]]}")
    col = e.get("columna") or {}
    for old in previous[-DAYS:]:
        c = old.get("columna") or {}
        if not c or not col:
            continue
        if _plain(c["autor"]) == _plain(col.get("autor") or ""):
            out.append(f"columna: {c['autor']} ya firmó el {old['date']}")
        start = [" ".join(_grams(x["cuerpo"][0], 3)[:1]) for x in (c, col)]
        if start[0] and start[0] == start[1]:
            out.append(f"columna: empieza como la del {old['date']} («{start[0]}…»)")
    return out


def imagenes(page, root):
    """Local pictures of a page that are missing or are not pictures."""
    out = []
    text = Path(page).read_text(encoding="utf-8")
    for src in sorted(set(re.findall(r'<img[^>]+src="([^"]+)"', text))):
        src = html.unescape(src).split("?")[0]
        if re.match(r"(https?:)?//|data:", src):
            continue
        f = (Path(page).parent / src).resolve()
        head = f.read_bytes()[:12] if f.is_file() else b""
        if not (head.startswith((b"\x89PNG", b"\xff\xd8", b"GIF8")) or head[8:12] == b"WEBP" or f.suffix == ".svg" and head):
            out.append(f"imagen rota en {Path(page).name}: {src}")
    return out


def _browser():
    return next((b for b in BROWSERS if os.path.exists(b)), None) or shutil.which("google-chrome") or shutil.which("chromium")


def movil(page, png):
    """Photographs the page at phone width. Returns (errors, warnings)."""
    exe = _browser()          # Chrome first: with Edge open on Windows, a headless Edge exits without doing anything
    if not exe:
        return [], ["no hay Edge ni Chrome: sin captura de móvil"]
    w, h = PHONE
    Path(png).unlink(missing_ok=True)
    # headless windows are never narrower than ~500 px, so the page goes inside a phone-sized frame
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        frame = Path(tmp) / "movil.html"
        frame.write_text(f'<!doctype html><body style="margin:0"><iframe id="f" src="{Path(page).resolve().as_uri()}" style="border:0;'
                         f'width:{w}px;height:{h}px"></iframe><p id="w"></p><script>f.onload=()=>setTimeout(()=>{{'
                         'w.textContent="ANCHO="+f.contentDocument.documentElement.scrollWidth},1500)</script>', encoding="utf-8")
        base = [exe, "--headless=new", "--disable-gpu", "--no-first-run", "--allow-file-access-from-files", "--hide-scrollbars",
                # the page would count this as a reader's visit
                "--host-resolver-rules=MAP *.supabase.co ~NOTFOUND",
                f"--window-size={max(w, 500)},{h}", "--virtual-time-budget=6000"]
        try:
            subprocess.run(base + [f"--user-data-dir={tmp}/a", f"--screenshot={Path(png).resolve()}", frame.as_uri()],
                           capture_output=True, timeout=60)
            dom = subprocess.run(base + [f"--user-data-dir={tmp}/b", "--dump-dom", frame.as_uri()], capture_output=True, timeout=60)
        except (subprocess.TimeoutExpired, OSError) as e:
            return [], [f"no se pudo hacer la captura de móvil ({type(e).__name__})"]
    m = re.search(rb"ANCHO=(\d+)", dom.stdout or b"")
    errors = [f"en el móvil la página mide {int(m.group(1))} px y la pantalla {w}: algo se sale"] if m and int(m.group(1)) > w + 1 else []
    return errors, ([] if m and Path(png).exists() else ["la captura de móvil no salió: míralo a mano"])


def revisar(e, previous, aliases, allowed=(), docs=None, png=None):
    """(errors, warnings) of an edition. With `docs`, also its page and its phone picture."""
    errors = nombres(e, aliases, allowed) + cortados(e) + formula(e)
    warnings = absolutos(e, aliases) + minusculas(e, aliases) + repetidos(e, previous)
    page = Path(docs or ROOT / "docs") / "ediciones" / f"{e['date']}.html"
    if docs and page.exists():
        errors += imagenes(page, docs)
        if png:
            a, b = movil(page, png)
            errors, warnings = errors + a, warnings + b
    return errors, warnings
