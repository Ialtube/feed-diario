# El Rincón del Feeder

Un periódico satírico que se escribe solo cada mañana con las partidas de League of Legends de tu grupo de amigos.

Cada día:

1. Un robot gratuito de GitHub descarga de la **API oficial de Riot** las partidas de las cuentas de `friends.json` (de 07:00 a 07:00), calcula las
   estadísticas, prepara una edición de plantilla y saca el sorteo.
2. Una tarea programada de Claude, en el ordenador del administrador, escribe la edición buena con esos datos y la sube.
3. Otro robot avisa en **Discord** cuando la edición de Claude ya está en la web.

Si la tarea de Claude no se ejecuta, queda publicada la edición de plantilla.

```
Edición diaria (GitHub)  ─► data/ (partidas y edición de plantilla) ─► docs/ ─► GitHub Pages
Tarea de Claude          ─► ai/edicion-AAAA-MM-DD.json ─► data/ y docs/
Aviso de la edición IA   ─► Discord
SoloQ Challenge (~10 min)─► data/soloq/ ─► docs/soloq/ y Discord
Previa de la noche       ─► Discord
```

Para programar, empieza por [`CLAUDE.md`](CLAUDE.md): estructura, comandos, qué escribe cada robot y qué no se toca. Cómo se escribe el periódico está en
[`ai/GUIA.md`](ai/GUIA.md).

> **¿Por qué no rewind.lol?** No tiene API pública y obliga a crear el perfil a mano desde su web. La API de Riot da más detalle (el daño, el oro y la visión de cada partida, comparados con el resto del equipo) y es oficial y gratuita.

---

## Ver cómo queda sin configurar nada

Necesitas Python 3.10 o superior.

```bash
python -m roast demo
```

Genera 7 días de partidas inventadas y la web en `demo_site/index.html`. Ábrela con el navegador.

```bash
python -X utf8 -m pytest -q
```

---

## Puesta en marcha (unos 20 minutos)

### 1. Clave de la API de Riot

1. Entra en <https://developer.riotgames.com> con tu cuenta de Riot.
2. Arriba verás una **Development API Key**. Sirve para probar, pero **caduca cada 24 horas**.
3. Para que el robot funcione solo, pide una **Personal API Key**: *Register Product → Personal API Key*. Descríbelo como «web privada para un grupo de amigos que muestra sus estadísticas diarias». Riot suele aprobarla en unos días y no caduca.
4. Mientras llega, puedes usar la de desarrollo y renovarla a mano cada día (paso 3).

Con la clave puedes comprobar en local que encuentra a todos:

```bash
RIOT_API_KEY=RGAPI-xxxx python -m roast check
```

En PowerShell: `$env:RIOT_API_KEY="RGAPI-xxxx"; python -m roast check`

### 2. Sube la carpeta a GitHub

1. Crea una cuenta en <https://github.com> si no tienes.
2. *New repository* → nombre, por ejemplo, `feed-diario`.
   - **Público** si vas a usar GitHub Pages (opción A).
   - **Privado** si vas a usar Cloudflare Pages con acceso restringido (opción B).
3. Sube esta carpeta. Lo más fácil es con [GitHub Desktop](https://desktop.github.com): *Add existing repository*, eliges la carpeta y *Publish*. Con la terminal:

```bash
git init
git add .
git commit -m "El Rincón del Feeder"
git branch -M main
git remote add origin https://github.com/TU_USUARIO/feed-diario.git
git push -u origin main
```

### 3. Mete los secretos

En el repositorio: *Settings → Secrets and variables → Actions*.

| Tipo | Nombre | Valor | ¿Obligatorio? |
|---|---|---|---|
| Secret | `RIOT_API_KEY` | Tu clave de Riot | Sí |
| Secret | `DISCORD_WEBHOOK_URL` | URL del webhook del canal | No |

Para el webhook de Discord: en tu servidor, *Ajustes del canal → Integraciones → Webhooks → Nuevo webhook → Copiar URL*.

### 4. Publica la web (elige una)

**Opción A: GitHub Pages.** Lo más sencillo; la web es pública, pero la URL solo la conoce quien se la pases.

1. *Settings → Pages → Build and deployment → Deploy from a branch*.
2. Rama `main`, carpeta `/docs`, *Save*.
3. En un par de minutos estará en `https://TU_USUARIO.github.io/feed-diario/`. Pon esa URL en `config.json` → `site_url`.

**Opción B: Cloudflare Pages + Access.** Repo privado y web cerrada: solo entran los correos que tú digas.

1. Cuenta gratis en <https://dash.cloudflare.com> → *Workers & Pages → Create → Pages → Connect to Git*.
2. Elige el repo. *Build command*: vacío. *Build output directory*: `docs`.
3. Cada vez que el robot guarde la edición del día, Cloudflare la publica sola.
4. Para cerrarla: *Zero Trust → Access → Applications → Add → Self-hosted*, pon el dominio `*.pages.dev` del proyecto y una regla *Emails* con los correos de tus amigos. Entran con un código que les llega al correo. El plan gratuito permite hasta 50 personas.

### 5. Saca la primera edición

*Actions → Edición diaria → Run workflow*. En 1–2 minutos verás la edición en la web. Después sale sola cada día (cron de las 06:15 UTC) con
las partidas que terminaron entre las 07:00 del día anterior y las 07:00 de su fecha.

> GitHub retrasa los trabajos programados, a veces varias horas. Por eso la tarea de Claude lanza el robot si aún no ha pasado.

---

## Añadir o quitar amigos

Edita `friends.json`:

```json
{"riot_id": "Nombre#TAG", "alias": "Como queráis llamarlo"}
```

- `riot_id` es el Riot ID exacto, con mayúsculas, espacios, acentos y el tag después de `#`.
- Para desactivar a alguien sin borrarlo, añade `"enabled": false`.
- Varias cuentas con el mismo `alias` son la misma persona (smurfs).

## Ajustes (`config.json`)

| Campo | Para qué |
|---|---|
| `site_title`, `site_tagline` | Nombre y lema del periódico |
| `region`, `platform` | `europe` / `euw1` para EUW |
| `timezone` | Zona horaria para la fecha de cada edición |
| `max_backfill_hours` | Máximo que mira hacia atrás si el robot se salta días |
| `ignored_queues` | Colas que no cuentan (Arena, personalizadas...) |
| `items_per_player` | Cuántas noticias como máximo por jugador y día |
| `cierre_apuestas` | Hora a la que cierran los mercados de la Lonja |
| `site_url` | Dirección pública, para los enlaces de Discord |
| `supabase_url`, `supabase_anon_key` | Dónde se guarda lo que escriben los lectores |

## Cómo se decide quién es el peor del día

Cada partida suma «puntos de vergüenza»: muertes, poca cuota de daño (salvo soportes), ser el que menos daño hizo del equipo, perder, 10 o más muertes y poca participación en kills. Restan las kills, las asistencias y ganar con buen KDA. El peor del día es quien tiene la media más alta, y se suma medio punto por derrota.

En la **general de la vergüenza**, el peor de cada día suma 5 puntos, el segundo 3, el tercero 2 y el cuarto 1.

Las cifras de las noticias salen de los datos de las partidas: si un titular dice «el 12 % del daño de su equipo», es lo que pasó. Las remakes (menos de 5 minutos) no cuentan.

## La edición de Claude

La tarea programada `feed-diario-edicion-ia` se lanza sobre las 09:25 y publica **una sola edición al día**. Si el ordenador estaba apagado, la app la lanza
al abrirse. Gasta del plan de Claude, no de una clave de API. Si la de hoy ya está publicada, no hace nada.

**Para pedir una noticia o una edición especial**, apúntala en [`eventos.md`](eventos.md), en «Pendientes»; vale el lápiz de la web de GitHub. Sale en la
siguiente edición sin publicar, igual que las propuestas de los lectores. En [`agenda.md`](agenda.md) decides el rumbo de la semana: qué sagas empujar, quién
descansa, qué especiales tocan.

## SoloQ Challenge

El reto de a ver quién llega más lejos en Solo/Dúo con una cuenta comprada de cero. Vive en
**`https://TU_USUARIO.github.io/feed-diario/soloq/`** y el periódico, que no cambia en nada más, lo enlaza con el botón
«🪓 SoloQ Challenge» del menú. Tiene su propio estilo: un tablón de madera con la clasificación clavada en el centro, la gráfica de LP de cada jugador
en otro papel debajo y, alrededor, placas talladas, un cartel de «Se busca» para el último, recortes de las noticias
del Rincón sobre el reto y las notas que clavan los lectores.

**Cómo va:**

1. **Inscripciones.** Cada uno apunta a mano su cuenta del reto en el «Bando de inscripción» del tablón: Riot ID,
   quién es del Rincón (la cuenta queda asociada a su nombre), mote, hasta dónde promete llegar y grito de guerra.
   Se guarda en Supabase (tablas `soloq_inscritos`, `soloq_notas`, `soloq_control`, `soloq_sugerencias` y
   `soloq_permisos` y `soloq_porra`: vuelve a ejecutar `supabase/setup.sql`). También
   puedes apuntar a alguien a mano en `config.json` → `soloq.a_mano`.
   **La porra** (en el tablón, bajo la gráfica): cada lector ordena a los apuntados como cree que quedarán; una porra por nombre
   (vale la última), se cierra al acabar el reto y enseña el puesto medio de la gente y quién va acertando. Se guarda en `soloq_porra`.
2. **La salida la das tú** desde el tablón: botón «🔒 El pistoletazo» (arriba a la derecha), fecha y hora de salida,
   de final si quieres (si no, dura `soloq.duracion_dias`) y la contraseña. La contraseña la comprueba Supabase
   (función `soloq_programar`; en `setup.sql` solo está su huella) y el robot recoge la fecha en su siguiente pasada.
   Se puede volver a poner para retrasar la salida o acabar antes. Desde la salida cuentan las partidas de Solo/Dúo.
   En local también vale `python -m roast soloq --empezar --dias 30` / `--terminar`.
3. **El robot** (workflow «SoloQ Challenge», cada ~10 minutos, con la misma `RIOT_API_KEY`) lee las inscripciones,
   mira la liga y las partidas de cada cuenta y regenera el tablón. Solo guarda si algo ha cambiado. Cuando acabe el
   reto deja de consultar a Riot; puedes desactivarlo en *Actions → SoloQ Challenge → Disable workflow*.
4. **Discord**: con el mismo `DISCORD_WEBHOOK_URL`, el robot avisa cuando pones la fecha y cuando empieza, manda **cada día a partir de las
   09:00** el parte del reto (la tabla con las subidas y bajadas del día anterior, quién se hunde, quién no jugó y una
   nota del tablón) y, al final, el podio y el castigo. Durante las inscripciones solo avisa si se apuntó alguien.
5. **El periódico**: mientras el reto está en juego, cada edición lleva al menos una noticia sobre él, que sale también clavada como recorte en el tablón.
6. **Buzón de sugerencias**: cualquiera pide en el tablón tarjetas, datos o cambios, y la tarea de Claude los hace al día siguiente **sin pedir permiso**.
   Discord anuncia cada cambio una vez. Las reglas están en [`ai/BUZON.md`](ai/BUZON.md).
7. **Moderar**: borra la fila en Supabase (*Table Editor → soloq_inscritos*, *soloq_notas* o *soloq_sugerencias*).

Ajustes en `config.json` → `soloq`:

| Campo | Para qué |
|---|---|
| `nombre`, `lema` | Nombre del reto y subtítulo |
| `duracion_dias` | Lo que dura desde el pistoletazo (vacío: hasta que lo termines) |
| `inicio`, `fin` | Opcional: fechas fijas (AAAA-MM-DD) en vez del pistoletazo a mano |
| `aviso_hora` | Hora a partir de la que sale el parte diario en Discord |
| `min_partidas` | Partidas mínimas para optar al trono |
| `max_inscritos` | Tope de cuentas (cuida el límite de la API de Riot) |
| `premio`, `castigo` | Lo que se juegan |
| `a_mano` | Inscripciones a mano: `[{"riot_id": "Nombre#TAG", "apodo": "…", "jugador": "slug", "objetivo": "DIAMOND"}]` |

Para verlo con datos inventados: `python -m roast soloq --demo` y abre `demo_site/soloq/index.html`.

## Comentarios y «Proponer noticia» (Supabase, gratis)

La web tiene dos cosas que necesitan guardar lo que escribe la gente:
- **Cartas al director**: comentarios al final de cada edición.
- **Proponer noticia**: un buzón donde cualquiera manda texto y foto o meme. La rutina IA lo revisa y
  lo publica al día siguiente en la sección **La Voz de Runeterra**.

GitHub Pages solo sirve páginas, así que esos datos van a [Supabase](https://supabase.com), que es
gratis. Tus amigos no necesitan cuenta para comentar ni para proponer. Hasta que lo configures, la
web muestra los formularios desactivados.

1. Crea una cuenta en supabase.com y un proyecto nuevo (*New project*; región Europa).
2. *SQL Editor → New query*, pega todo el archivo [`supabase/setup.sql`](supabase/setup.sql) y pulsa *Run*.
3. *Project Settings → API*: copia la **Project URL** y la clave **anon public**.
4. Ponlas en `config.json`, en `supabase_url` y `supabase_anon_key`, y súbelo a GitHub. La clave
   *anon* está pensada para ir en webs públicas; la *service_role* no la pongas nunca.
5. La siguiente edición ya sale con los formularios activos.

Para moderar, borra lo que no quieras desde Supabase, en *Table Editor → comentarios* o *propuestas*.
Las propuestas no se publican solas: la rutina descarta las que no son publicables. Aun así, la clave
es pública, así que cualquiera con la web podría escribir. Si alguien abusa, se puede cerrar con un
cambio de política.

## Comandos

Los de cada día, y cuáles publican, están en [`CLAUDE.md`](CLAUDE.md). `python -m roast --help` los lista todos.

## Límites y cosas a saber

- **Clave de desarrollo**: caduca cada 24 h. Si el robot falla con «HTTP 401/403», renueva la clave o consigue la Personal.
- **Límite de la API**: 100 peticiones cada 2 minutos. El cliente espera solo cuando hace falta; con 10 amigos sobra.
- **Arena y personalizadas** no cuentan (no hay equipos de 5 con los que comparar).
- La **primera edición** solo mira el último día. Para los anteriores, *Run workflow* con «Días anteriores a recuperar».
- **Normas de Riot**: la web lleva el aviso legal obligatorio. Una Personal Key es para uso propio o de un grupo pequeño; no la conviertas en un producto público.
- Es humor entre amigos: los textos se meten con cómo jugáis, no con quién sois. Si alguien del grupo no quiere salir, ponle `"enabled": false`.

## Memoria del periódico, lectores y ACE League

- **Canon** (`data/canon.json`): personajes, elenco ficticio, sagas, costumbres y chistes. Lo
  actualiza la edición de cada día; se ve en la página **Sagas** y en
  la «Ficha de Runeterra» de cada jugador.
- **Lectores**: «¿Quién eres?» (cuenta y smurfs), reacciones y comentarios en cada noticia, derecho de
  réplica del aludido, porra de quién será el peor, sorteo, visitas y «el cotilla del día». Todo vive en
  Supabase: si añades funciones nuevas, vuelve a ejecutar `supabase/setup.sql`.
- **ACE League**: edita [`data/ace_league.json`](data/ace_league.json) (también desde GitHub, con el
  lápiz) y añade los partidos con fecha, rival, resultado y marcador. El periódico abre su sección y
  lo cuenta como una temporada.
- **Riot**: además de las partidas, el robot descarga cada mañana la línea temporal de cada partida
  (primera sangre, muertes en el mismo sitio, objetivos) y los rangos de SoloQ y Flex para la Bolsa de LP.

## Juegos de los lectores

- **La jornada en 30 segundos** imprime todas las partidas del día en orden, así que la redacción ya no tiene que
  contarlas una a una.
- **Para los lectores**: «Tu edición» (lo que el periódico dice hoy de ti), el **jurado popular** (veredicto al día
  siguiente), «Mañana en El Rincón», **¿Quién fue?** (adivinar de quién es una partida) y la **Lonja de Coronas**
  (apuestas con la moneda del periódico; el robot calcula los saldos desde cero en cada edición, así que no se
  pueden trampear desde el navegador).
- **Discord**: avisa con la edición de la IA cuando la rutina la sube (no con la de imprenta) y por la tarde
  manda la previa de la noche con las cuotas (la hora depende de los retrasos de GitHub).
- Los juegos necesitan las tablas `jurado`, `quienfue` y `apuestas`: vuelve a ejecutar `supabase/setup.sql`.
- **Memes**: la redacción usa plantillas clásicas y el arte de los campeones (con sus aspectos), dibujados con
  memegen.link y guardados en `docs/img/memes/`. Las portadas de las ediciones especiales siempre llevan uno.
- **Biblioteca del grupo** ([`docs/img/biblioteca`](docs/img/biblioteca)): deja ahí tus memes y fotos (desde GitHub,
  *Add file → Upload files*) y descríbelos en su `LEEME.md`; la redacción los usa cuando encajan.
