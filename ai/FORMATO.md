# Formato de `ai/edicion-AAAA-MM-DD.json`

`python -X utf8 -m roast apply-ai ai/edicion-FECHA.json` lo valida y dice qué falla. No publica nada.

```json
{
  "piezas": [
    {"angulo": "a1", "peso": "grande", "portada": true, "formato": "crónica deportiva", "hilo": "la-moneda",
     "seccion": "DEPORTES", "headline": "…", "subtitulo": "…", "body": "Párrafo 1…\n\nPárrafo 2…",
     "campeon": "Kayn", "pie": "…", "meme_arriba": "…", "meme_abajo": "…"},
    {"angulo": "a4", "peso": "mediana", "formato": "parte policial", "headline": "…", "body": "…",
     "stat": "11", "stat_label": "muertes en 43 minutos"},
    {"angulo": "a9", "peso": "mediana", "formato": "noticia", "headline": "…", "body": "…",
     "meme": {"plantilla": "drake", "lineas": ["…", "…"]}, "pie": "…"},
    {"angulo": null, "player": "wolf", "peso": "breve", "formato": "breve", "seccion": "CULTURA", "headline": "…", "body": "…",
     "meme": {"campeon": "Zed", "aspecto": 1, "lineas": ["…", "…"]}},
    {"angulo": null, "peso": "mediana", "propuestas": [12, 13], "formato": "noticia", "headline": "…", "body": "…"}
  ],
  "columna": {"titulo": "…", "autor": "…", "cuerpo": ["párrafo 1", "párrafo 2"]},
  "gaceta": {"titular": "…", "cuerpo": "Párrafo 1…\n\nPárrafo 2…", "firma": "Valeria Puñoférreo"},
  "frase": "…",
  "tiempo": [{"jugador": "grangalax", "texto": "…"}],
  "horoscopo": [{"signo": "Top", "texto": "…"}, {"signo": "Jungla", "texto": "…"}, {"signo": "Mid", "texto": "…"},
                {"signo": "Tirador", "texto": "…"}, {"signo": "Soporte", "texto": "…"}],
  "jurado": {"pregunta": "¿…?", "opciones": ["…", "…"], "juicio": false},
  "manana": [{"texto": "¿…?"}],
  "promesas": [{"n": 1, "texto": "…"}],
  "jurado_veredicto": "…",
  "especial": null,
  "canon": {
    "hilos": [{"id": "la-moneda", "accion": "avanzar", "estado": "escalando", "resumen": "Qué pasa hoy.", "protagonistas": ["grangalax"]},
              {"accion": "abrir", "titulo": "La maldición del tabernero", "resumen": "…", "protagonistas": ["wolf"]},
              {"id": "carry-not-found", "accion": "cerrar", "resumen": "Cómo termina."}],
    "personajes": {"fr4nux": {"titulo": "…", "apodo": "…", "maldicion": "…", "rival": "…", "arco": {"tipo": "redención", "texto": "…"}}},
    "elenco": [{"nombre": "Barbanegra el Contable", "estado": "…"}, {"nombre": "Nuevo", "cargo": "…", "deseo": "…", "secreto": "…"}],
    "costumbres": [], "chistes": ["los que uses hoy, con el texto exacto del resumen"],
    "sindicato": [{"campeon": "Diana", "jugador": "grangalax", "motivo": "…"}]
  },
  "tarjetas": [], "sugerencias_tablon": [],
  "eventos_usados": [], "propuestas_descartadas": [], "replicas_descartadas": [],
  "estilo": {"pautas_nuevas": [], "pautas_retiradas": []},
  "firma": "Claude"
}
```

## Piezas

| Peso | Cuántas | Cuerpo (caracteres) |
|---|---|---|
| `grande` | 1–3, una con `portada: true` | 700–1.900 |
| `mediana` | 2–6 | 350–1.100 |
| `breve` | 3–10 | 90–450 |

- `headline` 8–140 y `subtitulo` hasta 220. Los párrafos se separan con `\n\n`.
- Como mucho **6 cifras por cada 100 palabras** en grandes y medianas (salvo ranking, telegrama, encuesta, anuncio y hace una semana).
- `angulo`: el `id` del dossier, sin repetir, o `null`. Como mucho la mitad pueden ser `usado el…` o `tema frecuente`.
- `player`: slug del protagonista si el ángulo no lo dice. `seccion`: si falta, la del ángulo.
- `hilo`: un id abierto, o el de uno que abras hoy (sin `id`, se saca del título). Tiene que estar también en `canon.hilos`.
- `replica: id` publica una réplica. `propuesta: id` o `propuestas: [ids]`, las de lectores; sin `seccion` salen en La Voz de
  Runeterra (máximo 6).
- `entrevistado`: el nombre corto. Tras la entradilla, cada turno empieza por raya (—) y alternan pregunta y respuesta.

**Formatos**: al menos 4 distintos, y ninguno en más del 40 % (salvo `breve`). noticia, crónica, crónica deportiva, parte policial,
entrevista, análisis, reportaje, perfil, editorial, carta al director, esquela, anuncio por palabras, telegrama, parte meteorológico,
previa, nota de prensa, comunicado oficial, juicio, boletín médico, encuesta, ranking, hace una semana, fe de erratas, breve.

Algunos solo valen en su sección: parte meteorológico en EL TIEMPO; parte policial en SUCESOS; juicio en SUCESOS o POLÍTICA; boletín
médico en SALUD; editorial en OPINIÓN o EDITORIAL; carta al director en OPINIÓN o CARTAS; esquela en SUCESOS, NECROLÓGICAS, CULTURA o
SOCIEDAD; crónica deportiva en DEPORTES, DERBI, ACE LEAGUE o SOLOQ CHALLENGE.

## Una foto por pieza, como mucho

- Nada: las grandes y medianas con ángulo llevan solas el arte de su campeón. `campeon` lo cambia; `meme_arriba` y `meme_abajo`
  (hasta 60) le ponen texto.
- `meme` de plantilla (`plantilla`, `lineas`) o sobre un campeón (`campeon`, `aspecto`, dos `lineas`).
- `imagen`: `"biblioteca/archivo.png"` o un archivo de `docs/img/`.
- Sin foto, `stat` (hasta 16) y `stat_label` (hasta 50) imprimen un cartel. `pie`, hasta 200.

Los memes los dibuja `apply-ai`. No se descarga ni se enlaza ninguna imagen de internet.

## Lo demás

| Campo | Tamaño |
|---|---|
| `columna` | 1–6 párrafos de 20–900; título 5–120 |
| `gaceta` | cuerpo 150–900; titular 8–140 |
| `frase` | 10–220 |
| `tiempo` | 30–220 por jugador, y todos los que jugaron |
| `horoscopo` | 30–260 por signo, los cinco |
| `jurado` | pregunta 10–160; 2–4 opciones de hasta 60 |
| `manana` | 1–3, de 15–160 |
| `promesas` | 20–400 cada una, todas las de ayer |
| `jurado_veredicto` | 30–500, si votó alguien |
| `especial` | `antetitulo` 3–40, `titulo` 5–120, `subtitulo` hasta 260, `tema`: rojo, oro, negro, verde, azul o morado |
| `estilo.pautas_nuevas` | 15–300 cada una |
| `canon` | resumen de hilo 10–400; estados: abierto, escalando, desenlace, cerrado; arcos: caída, redención, ascenso, decadencia, villano, secundario, en pausa; texto del arco 10–200; motivo del Sindicato 10–200 |

De `tiempo`, `horoscopo`, `jurado` y `manana` hacen falta dos o más; los que no vayan, fuera del archivo.
