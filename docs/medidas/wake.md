# "Oye sapo": medidas del detector

Prueba apartada: 120 activaciones y 200 clips de frases trampa (`tools/wake/salida/split.json`).

| Modelo | Umbral | Activa | Clips con falsa alarma | FA/h |
|---|---|---|---|---|
| v1 | 0.90 | 93.3 % | 29 | 155 |
| v1 | 0.95 | 88.3 % | 18 | 96 |
| cand16 | 0.90 | 94.2 % | 32 | 171 |
| cand24 | 0.90 | 73.3 % | 16 | 86 |

Reentrenar no ayuda: el límite es el embedding congelado de openWakeWord.

## Confirmar con el reconocedor rápido (descartado)

Tras disparar oww se transcribe el último 1.5 s con el STT CTC (~140 ms) y se compara con `WakeMatcher`.

| Umbral texto | Activaciones que sobreviven (de 111) | Falsas que sobreviven (de 27) |
|---|---|---|
| 0.50 | 59 | 17 |
| 0.65 | 46 | 9 |
| 0.75 | 37 | 4 |

Pierde más de la mitad de las activaciones buenas para quitar dos tercios de las falsas. No sirve.

## Decisión

- Motor por defecto: `texto` (el reconocedor de siempre). `oww` queda como opción.
- El parche de la confirmación queda guardado fuera del repo (`Documents/sapo-noche/verificacion-2etapas.patch`).
- Lo siguiente que sí puede mejorar: grabar el banco con la voz real de yokis (`tools/medir/grabar_banco.py`) y reentrenar con ella como positivos; las voces sintéticas no representan su voz.
