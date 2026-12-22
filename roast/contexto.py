"""The short version of the daily context: what the newsroom reads before writing.

`ai-context` writes three things for a date:
  ai/contexto-FECHA.json          everything (kept for the validator's sake and for odd questions)
  ai/contexto-FECHA/resumen.md    what is needed to write the edition, one fact per line
  ai/contexto-FECHA/*.json        the detail behind the summary, to open only when a story needs it
"""
import json
import re
from datetime import date, timedelta

from . import canon as canon_mod
from .util import save_json

# The admin does not want the paper to talk about changes in the General's formula.
FORMULA = re.compile(r"f[óo]rmula", re.I)
EMPTY = (None, "", False, [], {}, 0)


def sin_formula(value):
    """A copy without the texts that mention the formula. The canon on disk is never touched."""
    if isinstance(value, dict):
        return {k: v for k, v in ((k, sin_formula(v)) for k, v in value.items()) if v is not None}
    if isinstance(value, list):
        out = []
        for v in value:
            if isinstance(v, dict) and any(isinstance(x, str) and FORMULA.search(x) for x in v.values()) and "id" not in v \
                    and "nombre" not in v:
                continue                                   # a dated note (chapter, habit, arc…): drop it whole
            v = sin_formula(v)
            if v is not None:
                out.append(v)
        return out
    return None if isinstance(value, str) and FORMULA.search(value) else value


def _j(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _full(d):
    """Without the empty fields: absent means none, no or zero."""
    if not isinstance(d, dict):
        return d
    out = {k: _full(v) for k, v in d.items()}
    return {k: v for k, v in out.items() if not any(v is e or (v == e and type(v) is type(e)) for e in EMPTY)}


def _pick(d, *keys):
    return {k: d[k] for k in keys if d.get(k) not in (None, "", [], {})}


def _personaje(p):
    arc = canon_mod.current_arc(p) or {}
    return _full({"alias": p.get("alias"), "titulo": canon_mod.current_title(p), "faccion": p.get("faccion"),
                  "apodos": canon_mod.texts((p.get("apodos") or [])[:1] + (p.get("apodos") or [])[1:][-2:]),
                  "maldiciones": canon_mod.texts((p.get("maldiciones") or [])[-2:]),
                  "rivales": canon_mod.texts((p.get("rivales") or [])[-1:]),
                  "arco": f'{arc["tipo"]}: {arc["texto"]}' if arc else None})


def _hilo(h):
    return dict(_pick(h, "id", "titulo", "estado", "tipo", "protagonistas", "reparto", "capitulos", "resumen"),
                ultimos=[f'{c["fecha"][5:]} {c["resumen"]}' for c in h.get("ultimos_capitulos", [])[-2:]])


def _lines(title, rows, note=""):
    rows = [r if isinstance(r, str) else _j(r) for r in rows]
    if not rows:
        return []
    return ["", f"## {title}" + (f" — {note}" if note else "")] + ["- " + r for r in rows]


DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
ROLES = {"TOP": "top", "JUNGLE": "jungla", "MIDDLE": "mid", "BOTTOM": "tirador", "UTILITY": "soporte"}


def _reto_ayer(datos, fecha):
    """The race's games of the edition's day (07:00 to 07:00), with role and LP: who played, where and what it cost."""
    since, until = f"{date.fromisoformat(fecha) - timedelta(days=1)} 07:00", f"{fecha} 07:00"
    out = []
    for p in datos or []:
        games = [f'{g["fin"][11:]} {g["campeon"]} {ROLES.get(g.get("posicion"), "")} {g["k"]}/{g["d"]}/{g["a"]} '
                 f'{"victoria" if g["victoria"] else "derrota"} {g["minutos"]} min' for g in p.get("partidas") or [] if since <= g["fin"] < until]
        if games:
            before = [liga for t, liga in p.get("historial_liga") or [] if t < since][-1:]
            steps = [f"{t[11:]} {liga}" for t, liga in p.get("historial_liga") or [] if since <= t < until]
            out.append(f'{p["nombre"]}: ' + "; ".join(games) + (f'. Liga: {" → ".join([*before, *steps])}' if steps else ""))
    return out


def resumen(ctx):
    c, est, mem = ctx["canon"], ctx["estilo"], ctx["memes"]
    sug, reto = ctx["soloq_sugerencias"], ctx.get("soloq_challenge")
    jugaron = {r["slug"] for r in ctx["clasificacion_hoy"]}
    out = [f'# Edición nº {ctx["numero"]} · {ctx["dia_semana"]} {ctx["fecha"]} · {", ".join(ctx["tipo_edicion"])}',
           f'Se jugó el {DIAS[(date.fromisoformat(ctx["fecha"]) - timedelta(days=1)).weekday()]} (de 07:00 a 07:00). '
           f'{ctx["dia_semana"].capitalize()} es hoy, el día de la edición.',
           "Lo que no aparece es cero, «no» o no lo hubo."]
    out += _lines("Pautas de estilo (mandan sobre la guía)", [p["texto"] for p in est["pautas"]])
    out += _lines("Correcciones nuevas del administrador", est["correcciones_nuevas"], "obliga a escribir pautas_nuevas")
    out += _lines("Agenda del editor", [f"{k}: {t}" for k, v in ctx["agenda"].items() for t in v])
    out += _lines("Eventos pendientes", ctx["eventos_pendientes"])
    out += _lines("Propuestas de lectores", ctx["propuestas_lectores"])
    out += _lines("Réplicas pendientes", ctx["replicas_pendientes"])
    if sug["pendientes"]:
        out += _lines("BUZÓN: sugerencias por decidir", sug["pendientes"], "lee ai/BUZON.md; datos en reto.json")
        out += _lines("Buzón: ya hechas", sug["ya_hechas"])
    out += _lines("Tarjetas clavadas en el tablón", sug["tarjetas_actuales"], "vuelve a mandarlas con las cifras de hoy")
    out += _lines("Prometido ayer", ctx["promesas_ayer"], "contéstalo en «promesas»")
    fb = ctx.get("lectores_ayer") or {}
    out += _lines("Lectores de ayer", [x for x in (
        fb.get("mas_reaccionadas") and {"mas_reaccionadas": fb["mas_reaccionadas"]},
        fb.get("comentarios") and {"comentarios": fb["comentarios"]},
        (ctx.get("jurado_ayer") or {}).get("total") and {"jurado": ctx["jurado_ayer"]},
        (ctx.get("quien_fue_ayer") or {}).get("jugaron") and {"quien_fue": ctx["quien_fue_ayer"]},
        ctx.get("cotillas") and {"cotillas": ctx["cotillas"]}) if x])
    out += _lines("Clasificación de la vergüenza de hoy", [_full(r) for r in ctx["clasificacion_hoy"]])
    d = ctx["dossier"]
    out += _lines("Blanco histórico", [d["blanco_historico"]] if d.get("blanco_historico") else [])
    out += _lines("Foco sugerido", [ctx["foco_sugerido"]] if ctx.get("foco_sugerido") else [])
    out += _lines("Juicio del mes", [ctx["juicio_del_mes"]] if ctx.get("juicio_del_mes") else [])
    out += _lines("Dossier de ángulos", [dict(_pick(a, "id", "tipo", "tema", "jugador", "titulo", "puntuacion", "novedad", "campeon"),
                                              datos=_full(a["datos"])) for a in d["angulos"]])
    out += _lines("Partidas del día", [_full(g) for g in ctx["partidas_detalle"]], "por jugador; mira la hora antes de contar el orden")
    out += _lines("Dúos y derbis", [_full(x) for x in (ctx.get("duos") or []) + (ctx.get("derbis") or [])])
    out += _lines("Totales y ausentes", [{"totales": _full(ctx["totales"]), "ausentes": ctx["ausentes"]}])
    if reto:
        head = {k: v for k, v in reto.items() if k not in ("clasificacion", "url", "inicio", "fin")}
        rows = [{k: v for k, v in _full(r).items() if k not in ("riot_id", "nivel", "winrate_reto", "empezo_en", "veredicto_web")}
                for r in reto.get("clasificacion") or []]
        out += _lines("SoloQ Challenge", [_full(head)] + rows)
        out += _lines("SoloQ Challenge: partidas de ayer", _reto_ayer(sug.get("datos_del_reto"), ctx["fecha"]),
                      "la hora es la del final; quien no sale aquí no jugó el reto")
    bolsa = [dict(_pick(f, "alias", "cuenta"), principal=bool(f.get("principal")),
                  **{q: _full(f[q]) for q in ("solo", "flex") if (f.get(q) or {}).get("delta") or (f.get(q) or {}).get("partidas")})
             for f in (ctx.get("bolsa_lp") or {}).get("filas", [])]
    out += _lines("Bolsa de LP: cuentas que se movieron", [f for f in bolsa if "solo" in f or "flex" in f],
                  "principal false = smurf; sin delta no se escribe")
    ace = ctx.get("ace_league") or {}
    out += _lines("ACE League", [ace] if ace.get("partidos") else [])
    s, p = ctx.get("sorteo") or {}, ctx.get("porra") or {}
    out += _lines("Sorteo y porra", [x for x in (s.get("participantes") and {"sorteo": s}, p.get("apuestas") and {"porra": p}) if x])
    out += _lines("Lonja de Coronas", [_full(ctx["coronas"])] if (ctx.get("coronas") or {}).get("resueltos_hoy") else [])

    out += _lines("Canon: personajes", [f"{slug}: {_j(_personaje(x))}" for slug, x in c["personajes"].items() if slug in jugaron],
                  "solo los que jugaron; el resto, en canon.json")
    out += _lines("Canon: redacción", c["elenco"])
    out += _lines("Canon: hilos abiertos", [_hilo(h) for h in c["hilos_abiertos"]], "más capítulos en canon.json")
    out += _lines("Canon: hilos cerrados", [", ".join(h["id"] for h in c["hilos_cerrados"])] if c["hilos_cerrados"] else [],
                  "no reutilices estos id")
    out += _lines("Canon: últimas costumbres", canon_mod.texts(c["costumbres"][-8:]))
    out += _lines("Canon: chistes", [f'{j["texto"]} ({j.get("usos", 0)} usos, último {(j.get("fechas") or ["nunca"])[-1]})' for j in c["chistes"]])
    out += _lines("Canon: chistes que hoy descansan", c["chistes_cansados"])
    out += _lines("Canon: últimas denuncias del Sindicato", [_pick(x, "campeon", "jugador", "motivo") for x in c["sindicato"][-6:]])

    out += _lines("Ediciones recientes", [_pick(h, "fecha", "portada", "columna", "especial") for h in ctx["historial"]])
    if "lunes" in ctx["tipo_edicion"] or "primero de mes" in ctx["tipo_edicion"]:
        out += _lines("Resultados recientes para el resumen", [_pick(h, "fecha", "clasificacion") for h in ctx["historial"]])
    out += _lines("Columnas recientes", ctx.get("columnas_recientes") or [], "ni el mismo autor ni la misma premisa")
    out += _lines("Titulares recientes", ctx["titulares_recientes"])
    out += _lines("Gacetas recientes", ctx["gacetas_recientes"])
    out += _lines("Formatos recientes", [", ".join(ctx["formatos_recientes"])] if ctx["formatos_recientes"] else [])
    out += _lines("Expresiones gastadas", [" · ".join(ctx["expresiones_gastadas"])] if ctx["expresiones_gastadas"] else [], "prohibidas hoy")
    out += _lines("Memes: plantillas", [f'{m["id"]} ({m["lineas"]} líneas, {m["nombre"]}): {m["uso"]}' for m in mem["plantillas"]])
    out += _lines("Memes: aspectos de los campeones de hoy", [f'{k}: ' + ", ".join(f"{n} {t}" for n, t in v) for k, v in mem["aspectos"].items()])
    out += _lines("Memes: biblioteca del grupo", mem["biblioteca"])
    out += _lines("Memes recientes", [f'{m["fecha"]}: {m.get("plantilla") or "aspecto de " + str(m.get("campeon"))}' for m in mem["recientes"]])
    out += _lines("Jugadores (slug: nombre)", [", ".join(f"{a}: {b}" for a, b in ctx["jugadores"])])
    return "\n".join(out) + "\n"


def escribir(ctx, folder):
    """Writes the summary and its detail files. Returns the summary's path."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "resumen.md"
    path.write_text(resumen(ctx), encoding="utf-8")
    save_json(folder / "canon.json", ctx["canon"], indent=1)
    save_json(folder / "estilo.json", ctx["estilo"], indent=1)
    save_json(folder / "reto.json", {"soloq_challenge": ctx.get("soloq_challenge"),
                                     "datos_del_reto": ctx["soloq_sugerencias"].get("datos_del_reto"),
                                     "tipos_de_tarjeta": ctx["soloq_sugerencias"].get("tipos_de_tarjeta")}, indent=1)
    save_json(folder / "resto.json", {k: ctx.get(k) for k in ("bolsa_lp", "historial", "general_verguenza", "coronas", "mercados_de_hoy",
                                                              "ace_league", "sorteo", "porra", "videntes", "propuestas_ya_publicadas",
                                                              "imagenes_disponibles")}, indent=1)
    return path
