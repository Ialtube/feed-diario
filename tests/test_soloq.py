"""SoloQ Challenge: sign-ups, the starting gun, the robot's pass over Riot, standings, the board,
Discord and the newspaper."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from roast import soloq, soloq_web  # noqa: E402
from roast.dossier import _soloq as soloq_angles  # noqa: E402
from roast.site import page  # noqa: E402

HOUR = 3600 * 1000
CFG = {"timezone": "Europe/Madrid", "cutoff_hour": 7, "platform": "euw1", "site_title": "El Rincón del Feeder",
       "soloq": {"min_partidas": 2, "duracion_dias": 30, "castigo": "Paga la cena"}}
FRIENDS = [{"riot_id": "grangalax#OVD", "alias": "grangalax", "slug": "grangalax"}]
T0 = 1793512800000      # 2026-11-01 07:00 in Madrid


class ActualizarTest(unittest.TestCase):
    def test_the_refresh_button_wakes_the_robot_with_a_shared_progress_bar(self):
        for piece in ('robot("actualizar")', 'robot("estado")', '$("#pasada-barra")', "Math.min(99,", "PASADA_MS=180000"):
            self.assertIn(piece, soloq_web.JS)


class RemakesTest(unittest.TestCase):
    """A short game is a remake only when the league did not count it."""

    def game(self, gid, fin, dur):
        return {"id": gid, "fin": fin, "dur": dur, "win": True}

    def test_early_surrender_that_moved_the_league_is_a_game(self):
        h = [[0, "GOLD", "III", 75, 7, 3], [20 * 60000, "GOLD", "II", 5, 8, 3]]
        games = [self.game("a", 15 * 60000, 253)]
        games[0]["rem"] = True
        self.assertTrue(soloq.revisar_remakes(games, h))
        self.assertNotIn("rem", games[0])

    def test_game_under_early_surrender_time_is_always_a_remake(self):
        # a crashed game remade by the team: Riot charged a few LP and counted it, but it is still a remake
        h = [[0, "GOLD", "IV", 95, 3, 2], [20 * 60000, "GOLD", "IV", 85, 3, 3]]
        games = [self.game("crash", 15 * 60000, 65)]
        self.assertTrue(soloq.revisar_remakes(games, h))
        self.assertTrue(games[0]["rem"])

    def test_short_game_without_league_step_is_a_remake(self):
        h = [[0, "GOLD", "III", 75, 7, 3], [20 * 60000, "GOLD", "III", 90, 8, 3]]
        games = [self.game("long", 10 * 60000, 1500), self.game("short", 12 * 60000, 65)]
        soloq.revisar_remakes(games, h)
        self.assertNotIn("rem", games[0])
        self.assertTrue(games[1]["rem"])

    def test_not_counted_yet_stays_a_remake_and_recovers_later(self):
        games = [self.game("short", 15 * 60000, 253)]
        soloq.revisar_remakes(games, [[0, "GOLD", "III", 75, 7, 3]])
        self.assertTrue(games[0]["rem"])
        soloq.revisar_remakes(games, [[0, "GOLD", "III", 75, 7, 3], [20 * 60000, "GOLD", "II", 5, 8, 3]])
        self.assertNotIn("rem", games[0])


class FakeRiot:
    """Serves accounts, Solo/Duo entries and matches; `ladder` is edited between passes."""

    def __init__(self):
        self.accounts = {"monedanueva#ovd": "p-gran", "lobo#euw": "p-lobo", "pato#euw": "p-pato"}
        self.ladder = {}
        self.games = {}

    def account_by_riot_id(self, name, tag):
        puuid = self.accounts.get(f"{name}#{tag}".lower())
        return {"puuid": puuid, "gameName": name, "tagLine": tag} if puuid else None

    def summoner_by_puuid(self, puuid):
        return {"profileIconId": 29, "summonerLevel": 30}

    def league_entries(self, puuid):
        e = self.ladder.get(puuid)
        return [dict(queueType="RANKED_SOLO_5x5", tier=e[0], rank=e[1], leaguePoints=e[2], wins=e[3], losses=e[4])] if e else []

    def match_ids(self, puuid, start_time_s=None, count=20, queue=None, start=0):
        ids = [m for m, (p, end, _) in self.games.items() if p == puuid and end // 1000 >= (start_time_s or 0)]
        return sorted(ids, reverse=True)[start:start + count]

    def match(self, mid):
        puuid, end, win = self.games[mid]
        part = {"puuid": puuid, "championName": "Urgot", "teamPosition": "TOP", "teamId": 100, "win": win,
                "kills": 3, "deaths": 7, "assists": 4, "totalDamageDealtToChampions": 20000, "totalDamageTaken": 15000,
                "goldEarned": 12000, "visionScore": 30, "totalMinionsKilled": 150, "firstBloodKill": True,
                "doubleKills": 1, "tripleKills": 1, "totalTimeSpentDead": 180}
        mate = {"puuid": "mate", "championName": "Lux", "teamPosition": "UTILITY", "teamId": 100, "win": win,
                "kills": 5, "deaths": 2, "assists": 2, "totalDamageDealtToChampions": 10000}
        return {"metadata": {"matchId": mid}, "info": {"queueId": 420, "gameEndTimestamp": end, "gameStartTimestamp": end - 1800000,
                                                       "gameDuration": 1800, "participants": [part, mate]}}


SIGN_UPS = [
    {"id": 1, "riot_id": "MonedaNueva # OVD", "apodo": "La Moneda", "jugador": "grangalax", "objetivo": "DIAMOND",
     "lema": "Este mes sí", "created_at": "2026-10-30T10:00:00+01:00"},
    {"id": 2, "riot_id": "Lobo#EUW", "apodo": "Lobo", "jugador": "nadie", "created_at": "2026-10-30T10:05:00+01:00"},
    {"id": 3, "riot_id": "Pato#EUW", "apodo": "Pato", "created_at": "2026-10-30T10:06:00+01:00"},
    {"id": 4, "riot_id": "NoExiste#EUW", "apodo": "Fantasma", "created_at": "2026-10-30T10:07:00+01:00"},
    {"id": 5, "riot_id": "sin almohadilla", "apodo": "Mal", "created_at": "2026-10-30T10:08:00+01:00"},
    {"id": 6, "riot_id": "LOBO#euw", "apodo": "Lobo bis", "created_at": "2026-10-30T10:09:00+01:00"},
]


class SoloQTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.datos = soloq.Datos(Path(self.tmp.name))
        self.riot = FakeRiot()

    def tearDown(self):
        self.tmp.cleanup()

    def r(self):
        return soloq.reto_de(CFG, self.datos)

    def test_sign_ups_are_cleaned_and_deduplicated(self):
        new = soloq.sincronizar(self.datos, SIGN_UPS, self.r(), FRIENDS, {"grangalax"}, T0)
        self.assertEqual(sorted(new), ["lobo#euw", "monedanueva#ovd", "noexiste#euw", "pato#euw"])
        c = self.datos.cuentas["monedanueva#ovd"]
        self.assertEqual((c["riot_id"], c["jugador"], c["persona"], c["objetivo"]),
                         ("MonedaNueva#OVD", "grangalax", "grangalax", "DIAMOND"))
        self.assertIsNone(self.datos.cuentas["lobo#euw"]["jugador"])     # an unknown slug is not trusted
        # an unreadable Supabase changes nothing; a row deleted in Supabase drops the account
        soloq.sincronizar(self.datos, None, self.r(), FRIENDS, set(), T0)
        self.assertEqual(self.datos.cuentas["pato#euw"]["estado"], "pendiente")
        soloq.sincronizar(self.datos, SIGN_UPS[:1], self.r(), FRIENDS, set(), T0)
        self.assertEqual(self.datos.cuentas["pato#euw"]["estado"], "baja")

    def test_pasted_riot_id_loses_invisible_direction_marks(self):
        # copied from Discord or WhatsApp, an ID comes wrapped in invisible bidi isolates (U+2066 / U+2069)
        self.assertEqual(soloq.clean_riot_id("⁦smilesdeath⁩#⁦6859⁩"), "smilesdeath#6859")
        self.assertEqual(soloq.clean_riot_id("​Lobo ﻿# EUW"), "Lobo#EUW")
        # and the page's form strips them before checking the format, so a pasted ID is not refused
        self.assertIn(r'form.riot_id.value.replace(/\p{Cf}/gu,"")', soloq_web.JS)

    def test_sign_up_phase_then_starting_gun(self):
        R = self.riot
        soloq.sincronizar(self.datos, SIGN_UPS, self.r(), FRIENDS, {"grangalax"}, T0 - 48 * HOUR)
        self.assertEqual(soloq.fase(self.r(), T0), "inscripcion")      # nobody plays until the admin says so
        soloq.actualizar(R, self.datos, self.r(), T0 - 47 * HOUR, log=lambda *_: None)
        self.assertEqual(self.datos.cuentas["noexiste#euw"]["estado"], "no_encontrado")
        self.assertEqual(self.datos.partidas, {})                       # no games are fetched before the start
        sq = soloq.resumen(CFG, T0 - 48 * HOUR, T0 - 24 * HOUR, datos=self.datos)
        self.assertEqual(sq["fase"], "inscripcion")
        self.assertEqual(sorted(sq["inscritos_del_dia"]), ["Lobo", "Pato", "grangalax"])
        angles = []
        soloq_angles(lambda tipo, slug, *a, **kw: angles.append((tipo, slug)), sq)
        self.assertIn(("soloq_inscripcion", "grangalax"), angles)
        notes = soloq.notas(soloq.puesta_al_dia(self.datos, self.r(), T0), "inscripcion", "2026-11-01")
        self.assertTrue(any("pistoletazo" in n["texto"] for n in notes))

        # the boss sets the date on the board (Supabase checks the password); the robot takes the newest one
        fila = {"id": 7, "inicio": "2026-11-01T20:00:00+01:00", "fin": None}
        self.assertTrue(soloq.aplicar_control(self.datos, fila))
        self.assertFalse(soloq.aplicar_control(self.datos, fila))        # already applied
        r = self.r()
        self.assertEqual((soloq.fase(r, T0), r["fin_ms"] - r["inicio_ms"]), ("inscripcion", 30 * 24 * HOUR))
        self.assertEqual(soloq.avisos_pendientes(self.datos, r, T0), ["programado"])
        self.assertEqual(soloq.cuando(r["inicio_ms"], r["tz"]), "domingo, 1 de noviembre de 2026 a las 20:00")
        self.assertIn("inicio", soloq.avisos_pendientes(self.datos, r, T0 + 14 * HOUR))
        payload = soloq.aviso_payload(soloq.cabecera(CFG, r, T0), CFG, "programado")
        self.assertIn("Empieza el domingo, 1 de noviembre de 2026 a las 20:00", payload["embeds"][0]["description"])

        r = soloq.empezar(self.datos, CFG, T0)
        self.assertEqual((soloq.fase(r, T0 + HOUR), r["fin_ms"]), ("en_juego", T0 + 30 * 24 * HOUR))
        self.assertEqual(soloq.fase(soloq.terminar(self.datos, CFG, T0 + 5 * HOUR), T0 + 6 * HOUR), "finalizado")

    def test_race_standings_board_discord_and_newspaper(self):
        R = self.riot
        soloq.sincronizar(self.datos, SIGN_UPS, self.r(), FRIENDS, {"grangalax"}, T0 - 2 * HOUR)
        soloq.actualizar(R, self.datos, self.r(), T0 - HOUR, log=lambda *_: None)    # brand-new accounts: unranked
        soloq.empezar(self.datos, CFG, T0)

        # first evening: everybody plays the placements
        t1 = T0 + 14 * HOUR
        n = 0
        for p, results in (("p-gran", [1, 1, 0, 1, 1]), ("p-lobo", [1, 0, 0, 0, 1]), ("p-pato", [1, 1, 1, 1, 1])):
            for win in results:
                R.games[f"EUW1_{n}"] = (p, t1 - (20 - n) * 40 * 60000, bool(win))
                n += 1
        R.ladder = {"p-gran": ("GOLD", "II", 50, 4, 1), "p-lobo": ("SILVER", "I", 80, 2, 3), "p-pato": ("GOLD", "IV", 0, 5, 0)}
        self.assertTrue(soloq.actualizar(R, self.datos, self.r(), t1, log=lambda *_: None))
        # next evening: the coin loses three and drops a division, Lobo wins two and goes up
        t2 = t1 + 24 * HOUR
        for p, win in (("p-gran", False), ("p-gran", False), ("p-gran", False), ("p-lobo", True), ("p-lobo", True)):
            R.games[f"EUW1_{n}"] = (p, t2 - (6 - n % 6) * 40 * 60000, win)
            n += 1
        R.ladder.update({"p-gran": ("GOLD", "III", 70, 4, 4), "p-lobo": ("GOLD", "IV", 20, 4, 3)})
        self.assertTrue(soloq.actualizar(R, self.datos, self.r(), t2, log=lambda *_: None))
        self.assertFalse(soloq.actualizar(R, self.datos, self.r(), t2 + HOUR, log=lambda *_: None))   # nothing new
        self.datos.save()
        datos = soloq.Datos(Path(self.tmp.name))          # what was saved reads back the same
        r = soloq.reto_de(CFG, datos)

        ref = soloq.ultimo_corte(r, t2)
        rows = soloq.puesta_al_dia(datos, r, t2, ref)
        self.assertEqual([x["nombre"] for x in rows], ["grangalax", "Lobo", "Pato"])   # the paper's name for the group
        gran, lobo, pato = rows
        self.assertEqual((gran["apodo"], gran["partidas"], gran["victorias"], gran["racha"], gran["lp_hoy"]),
                         ("La Moneda", 8, 4, -3, -80))
        self.assertEqual(gran["lp_reto"], -80)              # counted from its first league, after the placements
        self.assertEqual((lobo["liga"], lobo["lp_hoy"], lobo["cambio"]), ("Oro IV · 20 LP", 40, 1))   # overtakes Pato
        self.assertEqual((pato["cambio"], pato["lp_hoy"]), (-1, 0))
        self.assertEqual(gran["falta"], 2400 - 1370)
        self.assertEqual({m["tipo"] for m in soloq.movimientos(datos, r, ref, t2)}, {"descenso", "ascenso"})

        # every game keeps what the sheets need: damage, gold, vision, shares of the team, multikills
        g = datos.partidas["monedanueva#ovd"][0]
        self.assertEqual((g["dmg"], g["gold"], g["vis"], g["cs"], g["fb"], g["mk"], g["kp"], g["dp"]),
                         (20000, 12000, 30, 150, 1, 3, 0.875, 0.667))
        ficha = gran["ficha"]
        self.assertEqual((ficha["n"], ficha["dmg_media"], ficha["primeras_sangres"], ficha["dur_media"]), (8, 20000, 8, 1800))
        self.assertEqual(ficha["multi"][:2], [("Dobles", 0), ("Triples", 8)])
        self.assertEqual(ficha["lineas"][0]["nombre"], "Top")
        self.assertEqual(sum(f["n"] for f in ficha["franjas"]), 8)
        self.assertEqual(sum(d["n"] for d in ficha["dias"]), 8)
        self.assertIsNone(ficha["lp_derrota"])      # the robot saw several games at once: no one-game step to learn from
        # the history board: everybody's games, newest first, each with the LP the league history says it moved
        games, total = soloq.historial_global(datos, rows, r, t2, limit=5)
        self.assertEqual((total, len(games)), (20, 5))
        self.assertEqual([x["fin"] for x in games], sorted((x["fin"] for x in games), reverse=True))
        self.assertTrue(all(x["nombre"] and x["key"] for x in games))

        prizes = {t["premio"]: t for t in soloq.trofeos(rows, r, "en_juego")}
        self.assertEqual([prizes[k]["nombre"] for k in soloq.PRINCIPALES], ["grangalax", "Lobo", "Pato"])
        self.assertEqual({t["estado"] for k, t in prizes.items() if k in soloq.PRINCIPALES}, {"en_cabeza"})
        self.assertEqual((prizes["racha"]["nombre"], prizes["racha"]["dato"]), ("Pato", "5 victorias seguidas"))
        self.assertEqual(prizes["winrate"]["estado"], "vacante")          # nobody has 30 games yet
        self.assertEqual((prizes["speedrun"]["estado"], prizes["speedrun"]["nota"]),
                         ("en_cabeza", "Le faltan 230 LP para Platino."))
        self.assertIsNone(soloq.cumple(gran, r, "en_juego"))               # the test race asks for 2 games
        # Lobo reaches Platinum: the Speedrun is his for good
        datos.historial["lobo#euw"].append([t2 + HOUR, "PLATINUM", "IV", 0, 6, 3])
        later = soloq.puesta_al_dia(datos, r, t2 + 2 * HOUR)
        fast = next(t for t in soloq.trofeos(later, r, "en_juego") if t["premio"] == "speedrun")
        self.assertEqual((fast["nombre"], fast["estado"]), ("Lobo", "ganado"))
        datos.historial["lobo#euw"].pop()

        sq = soloq.resumen(CFG, ref, t2, datos=datos)
        self.assertEqual((sq["lider"], sq["dia_del_reto"]), ("grangalax", 2))
        self.assertEqual(sq["premios_del_reto"][0]["nombre"], "grangalax")
        self.assertEqual(sq["clasificacion"][0]["derrotas_dia"], 3)
        angles = []
        soloq_angles(lambda tipo, slug, *a, **kw: angles.append((tipo, slug)), sq)
        self.assertIn(("soloq_hundimiento", "grangalax"), angles)
        self.assertIn(("soloq_ascenso", None), angles)       # Lobo is not in the group: no player page

        payload = soloq.aviso_payload(soloq.resumen(CFG, ref - 24 * HOUR, ref, datos=datos), CFG, "diario",
                                      "https://x.github.io/feed-diario", {"texto": "Nota", "firma": "Anónimo"})
        self.assertEqual(payload["embeds"][0]["url"], "https://x.github.io/feed-diario/soloq/")
        self.assertIn("grangalax", payload["embeds"][0]["description"])
        datos.inscritos["avisos"] = {"inicio": r["inicio_ms"]}     # the starting gun was already announced
        self.assertEqual(soloq.avisos_pendientes(datos, r, T0 + 26 * HOUR), ["diario"])     # 09:00, the day after
        self.assertEqual(soloq.avisos_pendientes(datos, r, T0 + 24 * HOUR), [])             # 07:00: too early

        notes = soloq.notas(rows, "en_juego", "2026-11-03", ["Comisario Cobretuerca"])
        self.assertTrue(notes and all(n["texto"] and n["firma"] for n in notes))

        editions = [{"date": "2026-11-03", "window": [ref - 24 * HOUR, ref], "ai": {"version": 1},
                     "tablon": [{"texto": "La Moneda cae de cruz otra vez.", "firma": "Doña Tilt"}],
                     "items": [{"id": 3, "headline": "La Moneda se hunde en Oro", "body": "Tres seguidas.",
                                "section": "SOLOQ CHALLENGE", "player": "grangalax"}]}]
        out = Path(self.tmp.name) / "web"
        soloq_web.build(CFG, datos, out, t2, roster=[{"slug": "grangalax", "alias": "grangalax"}], editions=editions)
        page = (out / "index.html").read_text(encoding="utf-8")
        for text in ("Clasificación oficial", "La gráfica", "La Moneda", "Oro III", "NoExiste#EUW", "Bando de inscripción",
                     "Muro de la vergüenza", "La Moneda se hunde en Oro", "ediciones/2026-11-03.html#p-3", "La porra", 'id="porra-form"',
                     "Volver a El Rincón del Feeder", "El pistoletazo", "Historial de partidas", "Fichas de los jugadores",
                     'data-premio="racha"', "Premios principales", "Premios secundarios · 5 € cada uno", "Límite de partidas", "Forzar la pasada",
                     'id="pasada"'):
            self.assertIn(text, page)
        # the newsroom's notes are gone and the readers' corner starts right under the chart
        self.assertNotIn("La Moneda cae de cruz otra vez.", page)
        self.assertNotIn("notas-lectores", page)
        self.assertLess(page.index("La gráfica"), page.index('data-slot="0"'))
        self.assertLess(page.index('data-slot="0"'), page.index("Historial de partidas"))
        self.assertLess(page.index("Historial de partidas"), page.index("Fichas de los jugadores"))
        ranking = soloq.ranking_trofeo("racha", rows, r, "en_juego")
        self.assertEqual([e["nombre"] for e in ranking][0], "Pato")
        self.assertEqual(len(ranking), 3)
        self.assertEqual([e["key"] for e in soloq.ranking_trofeo("campeon", rows, r, "en_juego")], [x["key"] for x in rows])
        self.assertTrue((out / "datos.json").exists() and (out / "soloq.js").exists())

    def test_the_board_and_the_sheets_keep_every_game_past_300(self):
        R = self.riot
        soloq.sincronizar(self.datos, SIGN_UPS, self.r(), FRIENDS, {"grangalax"}, T0 - 2 * HOUR)
        soloq.actualizar(R, self.datos, self.r(), T0 - HOUR, log=lambda *_: None)
        soloq.empezar(self.datos, CFG, T0)
        t1, t2 = T0 + 14 * HOUR, T0 + 38 * HOUR
        for n, p in enumerate(["p-pato"] * 5 + ["p-lobo"]):
            R.games[f"EUW1_{n}"] = (p, t1 - (10 - n) * 40 * 60000, True)
        R.ladder = {"p-gran": ("GOLD", "II", 50, 4, 1), "p-lobo": ("SILVER", "I", 80, 2, 3), "p-pato": ("GOLD", "IV", 0, 5, 0)}
        self.assertTrue(soloq.actualizar(R, self.datos, self.r(), t1, log=lambda *_: None))
        r = self.r()
        pato = [g for g in self.datos.partidas["pato#euw"] if r["inicio_ms"] <= g["fin"] <= t2 and not g.get("rem")]
        self.assertTrue(pato)
        # Lobo plays 320 more games after Pato's last one: Pato's must not fall off the board nor out of his sheet
        base = self.datos.partidas["lobo#euw"][0]
        self.datos.partidas["lobo#euw"] += [dict(base, id=f"EUW1_9{i:04d}", fin=t2 - 1000 * (i + 1)) for i in range(320)]
        games, total = soloq.historial_global(self.datos, soloq.puesta_al_dia(self.datos, r, t2), r, t2)
        self.assertEqual(len(games), total)
        self.assertGreater(total, 320)
        html, _ = soloq_web.render(CFG, self.datos, t2)
        board = html[html.index('id="h-lista"'):html.index('id="h-vacio"')]
        self.assertEqual(board.count('data-k="pato#euw"'), len(pato))
        self.assertNotIn("más recientes)", html)
        slug = soloq.slug_key("pato#euw")
        sheet = html[html.index(f'id="ficha-{slug}"'):].split('<div class="ficha"')[0]
        recent = re.split(r"<section|</main>", sheet[sheet.index("Sus últimas partidas"):])[0]
        self.assertEqual(recent.count('data-k="pato#euw"'), min(len(pato), 10))

    def test_the_pool_gets_the_board_players_and_closes_with_the_race(self):
        r = soloq.reto_de(CFG, self.datos)
        soloq.sincronizar(self.datos, SIGN_UPS, r, FRIENDS, {"grangalax"}, T0 - 2 * HOUR)
        soloq.actualizar(self.riot, self.datos, r, T0 - HOUR, log=lambda *_: None)
        html, _ = soloq_web.render(CFG, self.datos, T0 - HOUR)
        feeder = json.loads(re.search(r"window\.SOLOQ=(\{.*?\});</script>", html, re.S).group(1))
        pool = feeder["porra"]
        self.assertGreaterEqual(len(pool["jugadores"]), 2)
        self.assertTrue(all(j["k"] and j["n"] for j in pool["jugadores"]))
        self.assertTrue(pool["abierta"])
        self.assertFalse(pool["viva"])                                   # nobody has played yet: nothing to compare with
        self.assertIn("Se cierra cuando acabe el reto", html)
        self.assertIn('api("soloq_porra', soloq_web.JS)
        soloq.empezar(self.datos, CFG, T0, 30)
        late, _ = soloq_web.render(CFG, self.datos, T0 + 31 * 24 * HOUR)
        late_pool = json.loads(re.search(r"window\.SOLOQ=(\{.*?\});</script>", late, re.S).group(1))["porra"]
        self.assertFalse(late_pool["abierta"])
        self.assertIn("la porra está cerrada", late)

    def test_newspaper_only_gets_a_button(self):
        html = page({"site_title": "El Rincón del Feeder", "site_tagline": ""}, "x", "<p>cuerpo</p>", "../")
        self.assertIn('<a class="soloq" href="../soloq/index.html"', html)
        self.assertNotIn("pestanas", html)

    def test_empty_board_builds(self):
        out = Path(self.tmp.name) / "web"
        soloq_web.build(CFG, self.datos, out, T0)
        page = (out / "index.html").read_text(encoding="utf-8")
        self.assertIn("Nadie se ha apuntado todavía", page)
        self.assertIn("Inscripciones abiertas", page)
        self.assertIn("La porra se abre en cuanto haya al menos dos apuntados", page)   # nobody to bet on yet
        self.assertNotIn('id="porra-form"', page)
        self.assertIsNone(soloq.resumen(CFG, T0 - HOUR, T0, datos=self.datos))

    def test_example_board_until_the_starting_gun(self):
        cfg = dict(CFG, soloq=dict(CFG["soloq"], ejemplo=True, inicio="2026-11-01"))
        soloq.sincronizar(self.datos, SIGN_UPS[:1], soloq.reto_de(cfg, self.datos), FRIENDS, {"grangalax"}, T0 - 48 * HOUR)
        soloq.actualizar(self.riot, self.datos, soloq.reto_de(cfg, self.datos), T0 - 47 * HOUR, log=lambda *_: None)
        html, public = soloq_web.render(cfg, self.datos, T0 - 30 * HOUR)
        self.assertIn("Así se verá el tablón", html)
        self.assertIn("Clasificación oficial", html)                   # the made-up race
        self.assertIn("Lista de inscritos", html)                      # and the real sign-ups below it
        self.assertEqual(html.count('id="reloj"'), 1)
        self.assertEqual(public["clasificacion"][0]["riot_id"], "MonedaNueva#OVD")
        again, _ = soloq_web.render(cfg, self.datos, T0 - 29 * HOUR)
        self.assertEqual(html, again)                                   # the robot does not commit it every pass
        started, _ = soloq_web.render(cfg, self.datos, T0 + HOUR)
        self.assertNotIn("Así se verá el tablón", started)


class TrasElFinalTest(unittest.TestCase):
    """Once the last day is over the board keeps following the accounts, and the official table counts only
    the games the race allowed to each player (ritmo_diario × its days), whenever they play them."""
    CFG = dict(CFG, soloq={"min_partidas": 2, "min_final": 0, "inicio": "2026-11-01", "fin": "2026-11-02", "ritmo_diario": 2})
    INI = T0 - 7 * HOUR             # midnight of the 1st
    FIN = INI + 48 * HOUR           # two days: four official games each
    NOW = FIN + 24 * HOUR

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.datos = soloq.Datos(Path(self.tmp.name))
        for i, key in enumerate(("a#euw", "b#euw")):
            self.datos.cuentas[key] = {"riot_id": key.upper(), "apodo": key[0].upper(), "jugador": None, "estado": "ok",
                                       "puuid": "p-" + key[0], "inscrito": f"2026-10-30T10:0{i}:00+01:00"}
        I, F, m = self.INI, self.FIN, 5 * 60000
        # A: three games in the dates, his fourth after them, and two more that are no longer official
        self.plays("a#euw", [(I + 10 * HOUR, 1), (I + 12 * HOUR, 1), (I + 30 * HOUR, 0), (F + 5 * HOUR, 1), (F + 7 * HOUR, 1),
                             (F + 9 * HOUR, 1)])
        self.datos.historial["a#euw"] = [
            [I - HOUR, "GOLD", "IV", 0, 0, 0], [I + 10 * HOUR + m, "GOLD", "IV", 20, 1, 0], [I + 12 * HOUR + m, "GOLD", "IV", 40, 2, 0],
            [I + 30 * HOUR + m, "GOLD", "IV", 25, 2, 1], [F + 5 * HOUR + m, "GOLD", "IV", 45, 3, 1],
            [F + 7 * HOUR + m, "GOLD", "IV", 65, 4, 1], [F + 9 * HOUR + m, "GOLD", "III", 40, 5, 1]]
        # B: two in the dates and one after them: he still owes one
        self.plays("b#euw", [(I + 18 * HOUR, 0), (I + 19 * HOUR, 0), (F + 3 * HOUR, 1)])
        self.datos.historial["b#euw"] = [[I - HOUR, "GOLD", "III", 50, 0, 0], [I + 20 * HOUR, "GOLD", "III", 10, 0, 2],
                                         [F + 3 * HOUR + m, "GOLD", "III", 30, 1, 2]]

    def tearDown(self):
        self.tmp.cleanup()

    def plays(self, key, games):
        self.datos.partidas[key] = [{"id": f"{key}-{i}", "fin": fin, "dur": 1800, "champ": "Urgot", "cid": "Urgot", "win": bool(win),
                                     "k": 3, "d": 7, "a": 4} for i, (fin, win) in enumerate(games)]

    def r(self):
        return soloq.reto_de(self.CFG, self.datos)

    def test_the_live_table_keeps_counting_and_the_official_one_stops_at_the_allowed_games(self):
        r = self.r()
        self.assertEqual((soloq.fase(r, self.NOW), soloq.partidas_oficiales(r)), ("finalizado", 4))
        vivo = {x["apodo"]: x for x in soloq.puesta_al_dia(self.datos, r, self.NOW, vivo=True)}
        self.assertEqual([(x["puesto"], x["partidas"], x["victorias"], x["liga"]) for x in (vivo["A"], vivo["B"])],
                         [(1, 6, 5, "Oro III · 40 LP"), (2, 3, 1, "Oro III · 30 LP")])
        self.assertIsNone(vivo["A"]["al_dia"])                  # nobody owes or is ahead of anything any more
        games, total = soloq.historial_global(self.datos, list(vivo.values()), r, self.NOW, vivo=True)
        self.assertEqual(total, 9)
        ofi = soloq.oficial(self.datos, r, self.NOW)
        self.assertEqual([(x["apodo"], x["partidas"], x["victorias"], x["liga"], x["quedan"], x["estimada"]) for x in ofi],
                         [("B", 3, 1, "Oro III · 30 LP", 1, False), ("A", 4, 3, "Oro IV · 45 LP", 0, False)])
        # the newspaper and Discord keep the table as it was when the dates ran out
        cerrada = {x["apodo"]: x for x in soloq.puesta_al_dia(self.datos, r, self.NOW)}
        self.assertEqual((cerrada["A"]["partidas"], cerrada["A"]["liga"]), (3, "Oro IV · 25 LP"))

    def test_a_league_nobody_saw_is_estimated_from_the_games_in_between(self):
        # the robot was off while A played his last three wins: one step of 115 LP holds them (Oro IV 25 → Oro III 40),
        # and the official game is the first of the three
        h = self.datos.historial["a#euw"]
        del h[4:6]
        a = next(x for x in soloq.oficial(self.datos, self.r(), self.NOW) if x["apodo"] == "A")
        self.assertEqual((a["partidas"], a["liga"], a["estimada"], a["temporada"]), (4, "Oro IV · 63 LP", True, [3, 1]))

    def test_the_robot_keeps_reading_riot_after_the_end(self):
        riot = FakeRiot()
        riot.ladder = {"p-a": ("GOLD", "II", 10, 6, 1)}
        riot.games = {"EUW1_900": ("p-a", self.NOW - HOUR, True)}
        self.assertTrue(soloq.actualizar(riot, self.datos, self.r(), self.NOW, log=lambda *_: None))
        self.assertEqual((len(self.datos.partidas["a#euw"]), self.datos.historial["a#euw"][-1][1:4]), (7, ["GOLD", "II", 10]))

    def test_the_board_stays_live_and_opens_the_official_table(self):
        html, _ = soloq_web.render(self.CFG, self.datos, self.NOW)
        self.assertIn("Clasificación en vivo", html)
        self.assertIn('data-premio="oficial"', html)
        oficial = html.split('<section data-premio="oficial">')[1].split("</section>")[0]
        self.assertLess(oficial.index(">B<"), oficial.index(">A<"))          # B leads the official one...
        self.assertIn("Oro IV · 45 LP", oficial)
        self.assertIn("4 de 4", oficial)
        self.assertIn("le queda 1", oficial)
        filas = html.split('class="cab"')[1]
        self.assertLess(filas.index('data-key="a#euw"'), filas.index('data-key="b#euw"'))   # ...and A the live one
        self.assertNotIn('class="nq', filas)                                  # no «−N partidas» after the end
        campeon = html.split("Campeón del reto")[1][:900]
        self.assertIn(">B<", campeon)                                         # the prizes follow the official table


if __name__ == "__main__":
    unittest.main()
