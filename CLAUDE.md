# El Rincón del Feeder

Periódico satírico diario sobre las partidas de LoL de un grupo de amigos, y tablón del SoloQ Challenge. Python sin dependencias que genera HTML
estático en `docs/` (GitHub Pages, https://ialtube.github.io/feed-diario/); los lectores escriben en Supabase desde el navegador.

Aquí se hacen dos trabajos distintos:
- **Escribir la edición del día**: tarea programada de Claude. Todo está en `ai/GUIA.md`; este archivo no hace falta para eso.
- **Programar la web**: lo que sigue.

## Comandos

Siempre `python -X utf8 -m roast …` (sin `-X utf8`, los acentos fallan en Windows).

| Para | Comando |
|---|---|
| Tests | `python -X utf8 -m pytest -q` |
| Regenerar el periódico con los datos guardados | `… build` |
| Regenerar el tablón | `… soloq --solo-web` |
| Web de prueba con datos inventados, en `demo_site/` | `… demo` · `… soloq --demo` |
| Ver los avisos de Discord sin mandarlos | `… avisar --dry-run` · `… previa --dry-run` |
| Contexto de un día para la edición | `… ai-context --date AAAA-MM-DD` |
| Revisar una edición aplicada, con captura de móvil | `… ai-revisar --date AAAA-MM-DD` |
| Qué se subiría de una edición | `… ai-publicar --date AAAA-MM-DD --ensayo` |

Para verlo: servidor `feed` de `.claude/launch.json` (puerto 8766, sirve la raíz: abre `/docs/` o `/demo_site/`).

**Publican, avisan, gastan cuota de Riot o cambian el reto**: `run`, `backfill`, `rangos`, `check`, `avisar`, `previa`, `soloq` a secas,
`soloq --empezar`, `soloq --terminar`, `ai-publicar`, cualquier push a `main` y `gh workflow run`. Solo si el usuario lo pide.
La clave de Riot solo está en GitHub, así que en local fallan los que la usan.

Abrir una página en el navegador apunta una visita en Supabase, y sus formularios escriben de verdad: no los envíes para probar.

## Cómo está hecho

```
Riot → fetch.py → data/matches/ → analyze.py, roasts.py → data/editions/FECHA.json → site.py → docs/
                                                             ↑ ai.py (apply-ai) ← ai/edicion-FECHA.json ← Claude
Riot + Supabase → soloq.py → data/soloq/ → soloq_web.py → docs/soloq/
```

- `site.py` y `soloq_web.py` llevan dentro el HTML, el CSS y el JS de sus páginas. Son enormes: busca con grep, no los leas enteros.
- `ai.py` valida y aplica; `contexto.py` hace el resumen; `revision.py`, la última mirada; `rutina.py`, el git de la edición.
- `canon.py` y `biblia.py` son la memoria de sagas y personajes; `dossier.py` saca los ángulos del día.
- `llm.py` reescribe las plantillas con la API de pago. Está apagado: no hay `ANTHROPIC_API_KEY` en GitHub. No la añadas.

## Quién escribe qué

| Quién | Cuándo | Escribe |
|---|---|---|
| Robot «Edición diaria» | cron 06:15 UTC, pero GitHub lo retrasa horas; suele lanzarlo la tarea de Claude | `data/`, `docs/` |
| Tarea de Claude | sobre las 09:25, o al abrir la app | `ai/edicion-*.json`, `data/`, `docs/` (menos `docs/soloq/`), `eventos.md` |
| Robot «Aviso de la edición IA» | al subirse `ai/edicion-*.json` | `data/editions/` (marca `avisado`) y Discord |
| Robot «SoloQ Challenge» | cada ~10 min, se encadena solo | `data/soloq/`, `docs/soloq/` y Discord |
| Robot «Previa de la noche» | cron 16:00 UTC, con retraso | solo Discord |
| El usuario, desde GitHub | cuando quiere | `agenda.md`, `eventos.md`, `friends.json`, `data/ace_league.json`, `docs/img/biblioteca/` |

- **No se edita a mano** nada de `docs/` (salvo `docs/img/biblioteca/`) ni de `data/`: se cambia el generador y se regenera. Dos excepciones en `data/`:
  `ace_league.json` y `soloq/buzon_decisiones.json`.
- `main` se mueve cada 10 minutos. Trabaja en una rama o worktree y no toques la carpeta principal: la usa la edición diaria.
- En una rama de código, no incluyas `docs/` ni `data/` regenerados: chocan con los robots. Los regenera su siguiente pasada.

## Decisiones del usuario

- **No se anuncian los cambios en la fórmula de la General**: ni en el periódico, ni en la página de puntuación, ni en textos o pistas para la IA. Si
  tocas la puntuación, cambia el cálculo y nada más; si un texto visible queda desfasado, pregunta. (23-10-2026; en noviembre se
  coló en las ediciones porque la regla no estaba escrita aquí ni en la guía.)
- **El buzón del tablón se aplica sin pedir permiso** (14-11-2026). Procedimiento: `ai/BUZON.md`. Lo que programes a mano, apúntalo con
  `sugerencias.apuntar` o no saldrán el sello ni el aviso.
- **Una sola edición IA al día.** Publicada, no se reescribe.
- **Discord solo avisa de la edición de la IA**, nunca de la del robot.
- Los juegos y saldos se calculan en el robot, no en el navegador, para que nadie haga trampas.
- Los **smurfs** son cuentas de la misma persona (mismo `alias` en `friends.json`), pero la bolsa de LP va por cuenta.

## Trampas

- `config.json` lleva la clave **anon** de Supabase: es pública a propósito. La `service_role` no puede aparecer nunca.
- Una tabla o función nueva de Supabase no se crea sola: se añade a `supabase/setup.sql` y el usuario lo pega en el SQL Editor.
- `soloq-forzar` (función de Supabase) busca las pasadas por el nombre «SoloQ manual»: no cambies `run-name` en `soloq.yml`.
- Los `cron` de GitHub llegan con horas de retraso. Si algo necesita hora, no te fíes de ellos.
- El stash de git es común a todos los worktrees: no lo uses. Tampoco `git add -A` en la carpeta principal.
- Quitar una clave obligatoria del formato de edición rompe las antiguas: `build` regenera todas, desde el 12-10-2026.
- «SoloQ Amigos» es otro proyecto (`C:\Users\Inigo\Documents\soloq-amigos`), no este tablón.

## Hecho significa

1. Tests en verde, con uno nuevo si cambias comportamiento.
2. Si se ve en la web: `build` o `soloq --solo-web` sin error y mirado en escritorio y a 390 px.
3. Commit en la rama sin archivos generados. Subir a `main`, solo si el usuario lo pide.
