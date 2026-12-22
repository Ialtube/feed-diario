"""Command line.

  python -m roast run      fetch new matches, write today's edition, rebuild docs/, notify Discord
  python -m roast build    rebuild docs/ from the stored editions
  python -m roast check    check the Riot key and find every friend
  python -m roast demo     full pipeline with fake data -> demo_site/ (no key needed)
  python -m roast avisar   tell Discord that today's edition by Claude is out (once)
  python -m roast previa   the evening preview of the night's markets on Discord
  python -m roast informe  the editor's weekly report in informes/
  python -m roast ai-preparar / ai-revisar / ai-publicar   the daily routine's git and last look
  python -m roast soloq    the SoloQ Challenge: sign-ups, ranks and games -> docs/soloq/ (every ~10 minutes)
"""
import json
import argparse
from collections import Counter
import os
import re
import shutil
import sys
import time
from datetime import datetime, timedelta

from .ai import AIError, ai_status, apply_file, mark_stale_on_regenerate, prepare_games, read_events, write_context
from . import coronas
from . import informe
from . import revision, rutina
from .fetch import fetch_new_matches, fetch_ranks, fetch_timelines, resolve_players
from . import porra as porra_mod
from .rangos import market
from .soloq import resumen as soloq_resumen
from .llm import polish
from .notify import discord_payload, post_discord, post_previa, previa_payload
from .pipeline import make_edition
from .riot import RiotClient, RiotError
from . import correcciones
from .site import build_site
from .sorteo import draw
from .store import Store
from .util import ROOT, get_tz, load_config, load_friends

HOUR_MS = 3600 * 1000


def _client(cfg):
    key = os.environ.get("RIOT_API_KEY", "").strip()
    if not key:
        sys.exit("Falta la variable RIOT_API_KEY (ver README, paso 1).")
    return RiotClient(key, region=cfg["region"], platform=cfg["platform"])


def cmd_run(args):
    cfg, friends = load_config(), load_friends()
    store = Store(ROOT / "data")
    tz = get_tz(cfg["timezone"])
    now_ms = int(time.time() * 1000)
    date_str, day_start, end_ms = edition_window(cfg, datetime.now(tz))

    # The edition of day D holds the games that ended between the cut-off hour of D-1 and that of D,
    # whenever the robot runs: an evening session always lands, whole, in the next morning's paper.
    existing = store.edition(date_str)
    previous = next((e for e in sorted(store.editions(), key=lambda e: e["date"], reverse=True)
                     if e["date"] < date_str), None)
    start_ms = previous["window"][1] if previous else day_start   # no gaps and no overlaps
    start_ms = max(start_ms, now_ms - cfg["max_backfill_hours"] * HOUR_MS)
    number = existing["number"] if existing else len(store.editions()) + 1

    print(f"Edición nº {number} del {date_str}")
    client = _client(cfg)
    try:
        print("Buscando jugadores...")
        players = resolve_players(client, store, friends)
        print("Descargando partidas...")
        added = fetch_new_matches(client, store, players, since_ms=start_ms - 2 * HOUR_MS,
                                  max_per_player=cfg["max_matches_per_player"])
    except RiotError as e:
        sys.exit(f"Error con la API de Riot: {e}")
    print(f"  {added} partidas nuevas guardadas ({client.requests_made} peticiones a Riot)")
    # extras: what happened inside the games, and the ranked positions (never stop the paper for them)
    try:
        fetch_timelines(client, store, players, start_ms, end_ms)
        fetch_ranks(client, store, players, date_str)
    except RiotError as e:
        print(f"  ! No se pudieron descargar líneas temporales o rangos: {e}")

    edition = make_edition(cfg, store, players, start_ms, end_ms, date_str, number)
    edition["bolsa"] = market(store.ranks(), date_str, players)
    edition["soloq"] = soloq_resumen(cfg, start_ms, end_ms)
    print(f"  {edition['totals']['games']} partidas del grupo en la ventana, {len(edition['items'])} noticias")
    same_games = existing and {g["match"] for g in existing.get("games", [])} == {g["match"] for g in edition["games"]}
    if existing and existing.get("ai") and same_games and existing["window"] == edition["window"]:
        print("  La edición ya estaba hecha con estas mismas partidas: no se toca")
        return
    if existing and existing.get("ai"):
        edition = mark_stale_on_regenerate(existing, edition)
        print("  La edición ya tenía versión IA: se conservan columna/especial y queda marcada para reescribir")
    for k in ("quien_fue", "mercados"):        # the day's games never move once published
        if existing and k in existing:
            edition[k] = existing[k]
    prepare_games(edition, store.editions() + ([] if existing else [edition]), cfg)
    coronas.sync(cfg)
    if existing and existing.get("sorteo"):
        # the draw already happened: re-running the robot must not move it or re-check tickets
        edition["sorteo"], edition["generated_at"] = existing["sorteo"], existing["generated_at"]
        edition["porra"] = existing.get("porra")
    else:
        previous = next((e for e in sorted(store.editions(), key=lambda e: e["date"], reverse=True)
                         if e["date"] < date_str), None)
        edition["sorteo"] = draw(cfg, edition, previous)
        edition["porra"] = porra_mod.resolve(cfg, edition, previous)
        s = edition["sorteo"]
        print(f"  Sorteo: {'-'.join(map(str, s['combinacion']))}, {s['participantes']} boletos, "
              f"{len(s['acertantes'])} acertantes")
    if not args.no_llm:
        try:
            polish(edition, cfg["llm_model"])
        except Exception as e:  # the edition must come out even if the optional rewrite breaks
            print(f"  ! Fallo inesperado con Claude ({e!r}); se usan las plantillas")
    store.save_edition(edition)
    store.state["last_edition_end"] = end_ms
    store.save_state()
    build_site(cfg, friends, store.editions(), ROOT / "docs")
    print("Web regenerada en docs/")
    # Discord hears about the paper when Claude's edition is out (python -m roast avisar), never
    # about the robot's numbers: a notice with the edition still at the printer's is a wasted click.
    if not args.no_notify and edition.get("ai") and not edition["ai"].get("stale"):
        cmd_avisar(args)


def cmd_backfill(args):
    """Creates the editions of the N days before the first stored one (template text)."""
    cfg, friends = load_config(), load_friends()
    store = Store(ROOT / "data")
    tz = get_tz(cfg["timezone"])
    editions = sorted(store.editions(), key=lambda e: e["date"])
    anchor = editions[0]["window"][0] if editions else int(time.time() * 1000)
    since = anchor - args.days * 24 * HOUR_MS
    client = _client(cfg)
    try:
        players = resolve_players(client, store, friends)
        print(f"Descargando partidas de los {args.days} días anteriores...")
        added = fetch_new_matches(client, store, players, since_ms=since - 2 * HOUR_MS, max_per_player=100)
    except RiotError as e:
        sys.exit(f"Error con la API de Riot: {e}")
    print(f"  {added} partidas nuevas guardadas ({client.requests_made} peticiones a Riot)")

    created = 0
    for k in range(args.days, 0, -1):
        start = anchor - k * 24 * HOUR_MS
        end = start + 24 * HOUR_MS
        date_str = datetime.fromtimestamp((end - 1) / 1000, tz).date().isoformat()
        if store.edition(date_str):
            continue
        ed = make_edition(cfg, store, players, start, end, date_str, 0)
        store.save_edition(ed)
        created += 1
        print(f"  {date_str}: {ed['totals']['games']} partidas, {len(ed['items'])} noticias")

    # number every edition in date order
    for n, ed in enumerate(sorted(store.editions(), key=lambda e: e["date"]), start=1):
        if ed["number"] != n:
            ed["number"] = n
            store.save_edition(ed)
    if store.state.get("last_edition_end") is None and editions:
        store.state["last_edition_end"] = editions[-1]["window"][1]
    store.save_state()
    build_site(cfg, friends, store.editions(), ROOT / "docs")
    print(f"{created} ediciones nuevas. Web regenerada en docs/")


def cmd_rangos(args):
    """Only the ranked positions: stores today's (per account) and refreshes the LP market of today's paper."""
    cfg, friends = load_config(), load_friends()
    store = Store(ROOT / "data")
    date_str = edition_window(cfg, datetime.now(get_tz(cfg["timezone"])))[0]
    try:
        players = resolve_players(_client(cfg), store, friends)
        fetch_ranks(_client(cfg), store, players, date_str)
    except RiotError as e:
        sys.exit(f"Error con la API de Riot: {e}")
    edition = store.edition(date_str)
    if edition:
        edition["bolsa"] = market(store.ranks(), date_str, players)
        store.save_edition(edition)
        build_site(cfg, friends, store.editions(), ROOT / "docs")
        print(f"Bolsa de LP de la edición del {date_str} actualizada")


def _latest(store):
    eds = sorted(store.editions(), key=lambda e: e["date"])
    return eds[-1] if eds else None


def cmd_avisar(args):
    """Posts today's edition to Discord once, as soon as Claude has written it."""
    cfg = load_config()
    store = Store(ROOT / "data")
    ed = store.edition(args.date) if getattr(args, "date", None) else _latest(store)
    if not ed or not ed.get("ai"):
        print("La edición de hoy aún no tiene versión IA: no se avisa")
        return
    if getattr(args, "dry_run", False):
        sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps(discord_payload(ed, cfg, cfg.get("site_url", "")), ensure_ascii=False, indent=2))
        return
    if ed.get("avisado") and not getattr(args, "forzar", False):
        print(f"La edición del {ed['date']} ya se avisó a Discord")
        return
    try:
        if post_discord(ed, cfg):
            ed["avisado"] = ed["ai"]["version"]
            store.save_edition(ed)
    except Exception as e:
        print(f"  ! Fallo inesperado con Discord ({e!r})")


def cmd_previa(args):
    cfg = load_config()
    ed = _latest(Store(ROOT / "data"))
    if not ed:
        return
    if args.dry_run:
        sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps(previa_payload(ed, cfg, cfg.get("site_url", "")), ensure_ascii=False, indent=2))
        return
    post_previa(ed, cfg)


def cmd_informe(args):
    cfg = load_config()
    store = Store(ROOT / "data")
    coronas.sync(cfg)
    path = informe.write(cfg, store.editions(), args.dias)
    print(f"Informe escrito en {path.relative_to(ROOT)}" if path else "No hay ediciones")


def _roster(friends):
    return list({f["slug"]: {"slug": f["slug"], "alias": f["alias"]} for f in reversed(friends)}.values())[::-1]


def cmd_soloq(args):
    """The SoloQ Challenge: reads the sign-ups, follows every account in Riot, sends the Discord
    notices that are due and rebuilds docs/soloq/. --empezar / --terminar fire the starting gun and
    end the race (the admin does it by hand, from the «SoloQ Challenge» workflow)."""
    from . import canon as canon_mod
    from . import soloq, soloq_web, sugerencias
    from .notify import _post, _site_url
    cfg, friends = load_config(), load_friends()
    now_ms = int(time.time() * 1000)
    roster = _roster(friends)
    store = Store(ROOT / "data")
    cast = [c["nombre"] for c in (canon_mod.load().get("elenco") or []) if c.get("nombre")][:12]
    if args.demo:
        out = ROOT / "demo_site" / "soloq"
        soloq_web.build(cfg, soloq.demo(cfg, now_ms), out, now_ms, roster, None, "../", store.editions(), cast)
        print(f"Demo del SoloQ Challenge en {out / 'index.html'}")
        return
    datos = soloq.Datos()
    if not args.solo_web and soloq.aplicar_control(datos, soloq.leer_control(cfg)):
        r = soloq.reto_de(cfg, datos)
        datos.inscritos["actualizado"] = now_ms
        print(f"  Nueva fecha del jefe: empieza el {soloq.cuando(r['inicio_ms'], r['tz'])}"
              + (f" y acaba el {soloq.cuando(r['fin_ms'], r['tz'])}" if r["fin_ms"] else ""))
    r = soloq.reto_de(cfg, datos)
    avisos = []
    if args.empezar:
        if soloq.fase(r, now_ms) == "en_juego":
            sys.exit(f"El reto ya está en marcha desde el {r['inicio']}")
        r = soloq.empezar(datos, cfg, now_ms, args.dias)
        print(f"¡Pistoletazo! El reto empieza ahora" + (f" y acaba el {r['fin']}" if r["fin"] else " y dura hasta --terminar"))
    elif args.terminar:
        r = soloq.terminar(datos, cfg, now_ms)
        print("Reto terminado: la clasificación queda congelada")
    if not args.solo_web:
        filas = soloq.leer_supabase(cfg)
        if filas is None and cfg.get("supabase_url"):
            print("  ! No se pudieron leer las inscripciones de Supabase (se sigue con las que ya había)")
        nuevas = soloq.sincronizar(datos, filas, r, friends, {p["slug"] for p in roster}, now_ms)
        if nuevas:
            datos.inscritos["actualizado"] = now_ms
        # Riot is asked while taking sign-ups (to check the accounts) and during the race, plus a last
        # pass after the end to catch the final games; afterwards the table stays frozen
        if not r["fin_ms"] or now_ms < r["fin_ms"] + 2 * HOUR_MS:
            known = {rid.lower(): st["puuid"] for rid, st in store.state.get("players", {}).items() if st.get("puuid")}
            try:
                soloq.actualizar(_client(cfg), datos, r, now_ms, store.matches(), known)
            except RiotError as e:
                print(f"  ! Error con la API de Riot: {e}")
        ver = soloq.ddragon_version()
        if ver and ver != datos.inscritos.get("ddragon"):
            datos.inscritos["ddragon"] = ver
        accs, rejected = soloq.activos(datos, r)
        print(f"SoloQ Challenge ({soloq.fase(r, now_ms)}): {len(accs)} cuentas en el tablón, {len(rejected)} fuera"
              + (f", {len(nuevas)} inscripciones nuevas" if nuevas else ""))
        avisos += soloq.avisos_pendientes(datos, r, now_ms)
    # Discord: the starting gun, the daily notice (the newspaper's day, 07:00 to 07:00) and the end
    st = datos.inscritos.setdefault("avisos", {})
    today = datetime.now(get_tz(cfg["timezone"])).date().isoformat()
    done = {"diario": today, "programado": r["inicio_ms"], "inicio": r["inicio_ms"], "final": now_ms}
    for tipo in dict.fromkeys(avisos):
        cut = soloq.ultimo_corte(r, min(now_ms, r["fin_ms"] or now_ms))
        sq = (soloq.resumen(cfg, cut - 24 * HOUR_MS, cut, datos) if tipo == "diario" else
              soloq.resumen(cfg, cut, now_ms, datos)) or (None if tipo == "diario" else soloq.cabecera(cfg, r, now_ms))
        if not sq or (tipo == "diario" and sq["fase"] == "inscripcion" and not sq["inscritos_del_dia"]):
            st["diario"] = today                                              # nothing to tell today
            continue
        rows = soloq.puesta_al_dia(datos, r, now_ms, soloq.ultimo_corte(r, now_ms))
        note = (soloq.notas(rows, soloq.fase(r, now_ms), today, cast, limit=1) or [None])[0]
        payload = soloq.aviso_payload(sq, cfg, tipo, _site_url(cfg), note)
        if args.dry_run:
            sys.stdout.reconfigure(encoding="utf-8")
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        elif _post(payload):
            print(f"  Aviso del SoloQ Challenge a Discord ({tipo})")
            st[tipo] = done[tipo]
    # the suggestion box: what the readers asked for, and what waits for the admin's permission
    rows, perms = sugerencias.leer(cfg) if not args.solo_web else (None, None)
    if rows is None:
        rows, perms = datos.inscritos.get("buzon") or [], datos.inscritos.get("permisos") or []
    else:
        datos.inscritos["buzon"] = [{k: x.get(k) for k in ("id", "nombre", "texto", "created_at")} for x in rows[:60]]
        datos.inscritos["permisos"] = perms or []
    buzon = sugerencias.estados(rows, perms, store.editions(),
                                sugerencias.manuales(store.dir / "soloq" / "buzon_decisiones.json"))
    # what changed thanks to the suggestions is announced once on Discord
    nuevas = [b for b in sugerencias.hechas(buzon) if b["id"] not in st.get("hechas", [])]
    if nuevas and not args.solo_web:
        payload = {"username": f"{cfg['site_title']} · SoloQ", "content": "📮 Cambios en el tablón gracias a vuestras sugerencias",
                   "embeds": [{"title": "Lo que pidió la gente, hecho", "color": 0x2F5D1F,
                               **({"url": _site_url(cfg).rstrip("/") + "/soloq/"} if _site_url(cfg) else {}),
                               "description": "\n\n".join(f"✅ **«{b['texto'][:200]}»** ({b['nombre']})\n{b.get('motivo') or ''}"
                                                           for b in nuevas[:8])[:4000]}]}
        if args.dry_run:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        elif _post(payload):
            st["hechas"] = sorted(set(st.get("hechas", [])) | {b["id"] for b in nuevas[:8]})
    if not args.dry_run and (not args.solo_web or args.empezar or args.terminar):
        datos.save()
    soloq_web.build(cfg, datos, ROOT / "docs" / "soloq", now_ms, roster, datos.inscritos.get("ddragon"), "../",
                    store.editions(), cast, buzon)
    print("Tablón del SoloQ Challenge regenerado en docs/soloq/")


def cmd_build(args):
    cfg, friends = load_config(), load_friends()
    store = Store(ROOT / "data")
    build_site(cfg, friends, store.editions(), ROOT / "docs")
    print("Web regenerada en docs/")


def cmd_check(args):
    cfg, friends = load_config(), load_friends()
    store = Store(ROOT / "data")
    client = _client(cfg)
    try:
        players = resolve_players(client, store, friends)
        for p in players:
            ids = client.match_ids(p["puuid"], count=1)
            print(f"  OK  {p['riot_id']:<28} última partida: {ids[0] if ids else '(ninguna)'}")
    except RiotError as e:
        sys.exit(f"Error con la API de Riot: {e}")
    missing = len(friends) - len(players)
    print(f"{len(players)} jugadores encontrados" + (f", {missing} sin encontrar" if missing else ""))


def _today(cfg):
    return datetime.now(get_tz(cfg["timezone"])).date().isoformat()


def edition_window(cfg, now):
    """(date, start_ms, end_ms) of the edition whose cut-off was the last one before `now`."""
    cut = now.replace(hour=cfg["cutoff_hour"], minute=0, second=0, microsecond=0)
    if now < cut:
        cut -= timedelta(days=1)
    start = cut - timedelta(days=1)
    return cut.date().isoformat(), int(start.timestamp() * 1000), int(cut.timestamp() * 1000)


def cmd_ai_status(args):
    cfg = load_config()
    store = Store(ROOT / "data")
    date_str = args.date or _today(cfg)
    ed = store.edition(date_str)
    events = read_events()
    if not ed:
        print(f"SIN_EDICION {date_str}")
        return
    status = ai_status(ed)
    if status == "hecha":
        # One AI edition a day: once published it is not rewritten. New events and reader
        # proposals wait for tomorrow's edition.
        print(f"HECHA {date_str} eventos_pendientes={len(events)} (saldrán mañana)")
        print("NADA_QUE_HACER")
        return
    from .propuestas import fetch_pending
    props = fetch_pending(cfg, log=lambda *_: None)
    print(f"{status.upper()} {date_str} eventos_pendientes={len(events)} propuestas_pendientes={len(props)}")


def cmd_correcciones(args):
    """Applies the admin's corrections to the stored editions and rebuilds the site."""
    cfg, friends = load_config(), load_friends()
    store = Store(ROOT / "data")
    new = correcciones.sync(cfg, store)
    build_site(cfg, friends, store.editions(), ROOT / "docs")
    print(f"{len(new)} correcciones nuevas aplicadas. Web regenerada en docs/")


def cmd_ai_context(args):
    cfg = load_config()
    store = Store(ROOT / "data")
    new = correcciones.sync(cfg, store)       # the admin's corrections go into the style memory first
    if new:
        print(f"  {len(new)} correcciones nuevas del administrador incorporadas a la memoria de estilo")
    date_str = args.date or _today(cfg)
    try:
        path, ctx = write_context(store, date_str)
    except AIError as e:
        sys.exit(str(e))
    print(f"Contexto escrito en {path.relative_to(ROOT)}")
    print(f"Para escribir, lee {(path.with_suffix('') / 'resumen.md').relative_to(ROOT)} (el detalle está al lado)")
    print(f"  estado IA: {ctx['estado_ia']} · {len(ctx['dossier']['angulos'])} ángulos en el dossier · "
          f"{len(ctx['eventos_pendientes'])} eventos pendientes · {len(ctx['propuestas_lectores'])} propuestas de lectores · "
          f"{len(ctx['historial'])} días de historial")


def cmd_apply_ai(args):
    cfg, friends = load_config(), load_friends()
    store = Store(ROOT / "data")
    try:
        ed, clean, published = apply_file(store, args.file, args.date)
    except AIError as e:
        sys.exit(f"ERROR en el archivo de la IA: {e}")
    coronas.sync(cfg)
    build_site(cfg, friends, store.editions(), ROOT / "docs")
    if clean.get("formato") == 2:
        pesos = Counter(p["peso"] for p in clean["piezas"])
        summary = (f"{len(clean['piezas'])} piezas ({pesos['grande']} grandes, {pesos['mediana']} medianas, "
                   f"{pesos['breve']} breves), {len({p['formato'] for p in clean['piezas']})} formatos")
    else:
        summary = f"{len(clean['items'])} noticias reescritas, {len(clean['extra'])} artículos nuevos"
    print(f"Edición del {ed['date']} actualizada (versión IA {ed['ai']['version']}): " + summary
          + (", columna" if clean["columna"] else "") + (", edición especial" if clean["especial"] else "")
          + (f", {published} eventos publicados" if published else "")
          + (f", {len(clean['propuestas_usadas'])} propuestas de lectores" if clean["propuestas_usadas"] else "")
          + (f", {len(clean['propuestas_descartadas'])} descartadas" if clean["propuestas_descartadas"] else ""))
    print("Web regenerada en docs/")


def cmd_ai_preparar(args):
    try:
        rutina.preparar()
    except rutina.RutinaError as e:
        sys.exit(f"PARADA: {e}")
    cmd_ai_status(args)


def _revisar(date_str, captura=True):
    """Prints the last look at an applied edition. Returns True if nothing is broken."""
    store, friends = Store(ROOT / "data"), load_friends()
    eds = sorted(store.editions(), key=lambda e: e["date"])
    ed = next((e for e in eds if e["date"] == date_str), None)
    if not ed or ai_status(ed) != "hecha":
        print(f"ERROR la edición del {date_str} no está aplicada (apply-ai)")
        return False
    allowed = [f["riot_id"].split("#")[0] for f in friends]
    png = ROOT / "ai" / f"captura-{date_str}.png"
    errors, warnings = revision.revisar(ed, [e for e in eds if e["date"] < date_str], {f["alias"] for f in friends}, allowed,
                                        ROOT / "docs", png if captura else None)
    for x in errors:
        print("ERROR", x)
    for x in warnings:
        print("AVISO", x)
    if captura and png.exists():
        print(f"Captura de móvil: {png.relative_to(ROOT)} (sin conexión con los lectores: jurado y comentarios salen vacíos)")
    print("REVISIÓN: " + ("hay que corregir" if errors else "se puede publicar"))
    return not errors


def cmd_ai_revisar(args):
    named = re.search(r"\d{4}-\d{2}-\d{2}", args.archivo or "")
    if not _revisar(args.date or (named and named.group(0)) or _today(load_config())):
        sys.exit(1)


def cmd_ai_publicar(args):
    date_str = args.date or _today(load_config())
    if not _revisar(date_str, captura=False):
        sys.exit("PARADA: no se publica nada")
    try:
        rutina.publicar(date_str, code=args.con_codigo, dry=args.ensayo)
    except rutina.RutinaError as e:
        sys.exit(f"PARADA: {e}")


def cmd_demo(args):
    from .demo import DemoRiot, generate_matches

    cfg, friends = load_config(), load_friends()
    tz = get_tz(cfg["timezone"])
    data_dir, out_dir = ROOT / "demo_data", ROOT / args.out
    if data_dir.exists():
        shutil.rmtree(data_dir)
    store = Store(data_dir)
    now = datetime.now(tz).replace(hour=8, minute=0, second=0, microsecond=0)
    raw = generate_matches(friends, days=args.days, seed=args.seed, now=now, tz=tz)
    client = DemoRiot(friends, raw)
    players = resolve_players(client, store, friends, log=lambda *_: None)
    fetch_new_matches(client, store, players, since_ms=int((now - timedelta(days=args.days + 1)).timestamp() * 1000),
                      max_per_player=100, log=lambda *_: None)
    for i in range(args.days, 0, -1):
        end = now - timedelta(days=i - 1)
        start = end - timedelta(days=1)
        ed = make_edition(cfg, store, players, int(start.timestamp() * 1000), int(end.timestamp() * 1000),
                          end.date().isoformat(), args.days - i + 1)
        store.save_edition(ed)
    build_site(cfg, friends, store.editions(), out_dir)
    print(f"Demo con {len(raw)} partidas falsas y {args.days} ediciones en {out_dir}")
    print(f"Ábrela con: {out_dir / 'index.html'}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m roast", description="El Rincón del Feeder")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="edición de hoy")
    r.add_argument("--no-llm", action="store_true", help="no usar Claude aunque haya clave")
    r.add_argument("--no-notify", action="store_true", help="no avisar por Discord")
    r.set_defaults(fn=cmd_run)
    b = sub.add_parser("backfill", help="crear las ediciones de los días anteriores")
    b.add_argument("--days", type=int, default=7)
    b.set_defaults(fn=cmd_backfill)
    sub.add_parser("build", help="regenerar la web").set_defaults(fn=cmd_build)
    sub.add_parser("rangos", help="guardar los rangos de hoy y actualizar la bolsa de LP").set_defaults(fn=cmd_rangos)
    sub.add_parser("correcciones", help="aplica las correcciones del administrador y regenera la web").set_defaults(fn=cmd_correcciones)
    sub.add_parser("check", help="comprobar clave y jugadores").set_defaults(fn=cmd_check)
    s = sub.add_parser("ai-status", help="¿la edición de hoy ya tiene versión IA?")
    s.add_argument("--date")
    s.set_defaults(fn=cmd_ai_status)
    c = sub.add_parser("ai-context", help="prepara ai/contexto-FECHA.json para la rutina de Claude")
    c.add_argument("--date")
    c.set_defaults(fn=cmd_ai_context)
    pp = sub.add_parser("ai-preparar", help="pone el repositorio al día sin perder nada y dice qué toca")
    pp.add_argument("--date")
    pp.set_defaults(fn=cmd_ai_preparar)
    rv = sub.add_parser("ai-revisar", help="última mirada a la edición aplicada: nombres, cortes, imágenes, repeticiones y móvil")
    rv.add_argument("archivo", nargs="?", help="ai/edicion-FECHA.json; también vale --date")
    rv.add_argument("--date")
    rv.set_defaults(fn=cmd_ai_revisar)
    pb = sub.add_parser("ai-publicar", help="revisa, guarda solo los archivos de la edición y los sube a main")
    pb.add_argument("--date")
    pb.add_argument("--con-codigo", action="store_true", help="incluye roast/, tests/ y config.json (sugerencias del buzón)")
    pb.add_argument("--ensayo", action="store_true", help="enseña qué se subiría, sin guardar ni subir")
    pb.set_defaults(fn=cmd_ai_publicar)
    a = sub.add_parser("apply-ai", help="aplica ai/edicion-FECHA.json y regenera la web")
    a.add_argument("file")
    a.add_argument("--date")
    a.set_defaults(fn=cmd_apply_ai)
    v = sub.add_parser("avisar", help="avisa a Discord de la edición IA de hoy (una sola vez)")
    v.add_argument("--date")
    v.add_argument("--dry-run", action="store_true", help="enseña el mensaje sin mandarlo")
    v.add_argument("--forzar", action="store_true", help="avisa aunque ya se avisara")
    v.set_defaults(fn=cmd_avisar)
    pv = sub.add_parser("previa", help="la previa de la noche en Discord (mercados de la Lonja de Coronas)")
    pv.add_argument("--dry-run", action="store_true", help="enseña el mensaje sin mandarlo")
    pv.set_defaults(fn=cmd_previa)
    inf = sub.add_parser("informe", help="informe semanal de la redacción en informes/")
    inf.add_argument("--dias", type=int, default=7)
    inf.set_defaults(fn=cmd_informe)
    sq = sub.add_parser("soloq", help="SoloQ Challenge: inscripciones, rangos y partidas -> docs/soloq/")
    sq.add_argument("--solo-web", action="store_true", help="solo regenerar la web con los datos guardados")
    sq.add_argument("--demo", action="store_true", help="web de prueba con jugadores inventados en demo_site/soloq/")
    sq.add_argument("--empezar", action="store_true", help="pistoletazo de salida: el reto empieza ahora")
    sq.add_argument("--dias", type=int, help="con --empezar: cuántos días dura (por defecto, soloq.duracion_dias)")
    sq.add_argument("--terminar", action="store_true", help="acaba el reto ahora y congela la clasificación")
    sq.add_argument("--dry-run", action="store_true", help="enseña los avisos de Discord sin mandarlos ni guardar nada")
    sq.set_defaults(fn=cmd_soloq)
    d = sub.add_parser("demo", help="demo con datos falsos")
    d.add_argument("--days", type=int, default=7)
    d.add_argument("--seed", type=int, default=7)
    d.add_argument("--out", default="demo_site")
    d.set_defaults(fn=cmd_demo)
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
