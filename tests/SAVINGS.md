# Ahorro de tokens por herramienta — medición local (0 tokens de IA)

Generado por `tests/bench_savings.py`. **Método determinista, sin llamar al modelo:**
imágenes con la fórmula oficial de Anthropic `tokens = w·h/750` (exacto); texto con
`chars/4` — y como raw y tool son ambos texto, el **% de ahorro `(raw−tool)/raw` no
depende del divisor**, así que el porcentaje es robusto. Esto mide BYTES que entran al
contexto, no calidad (la calidad la cubre `parity.py` + los stress con subagentes).

## Herramientas que ahorran CONTEXTO directamente

| categoría | caso | tok CRUDO | tok TOOL | ahorro |
|---|---|---:|---:|---:|
| img view (768px) | render solidsight 1600×1200 | 2 560 | 590 | **77.0%** |
| img view (768px) | render 4K 3840×2160 | 11 059 | 442 | **96.0%** |
| img view (768px) | foto ref móvil 4032×3024 | 16 257 | 590 | **96.4%** |
| runq (poda log) | build 300 módulos + link error | 1 937 | 64 | **96.7%** |
| runq (poda log) | pytest 200 pass + 1 fail | 784 | 46 | **94.1%** |
| runq (poda log) | servicio 200 heartbeats + fatal | 944 | 56 | **94.1%** |
| peek (esqueleto) | módulo 60 funciones | 1 768 | 744 | **57.9%** |
| peek (esqueleto) | módulo 150 funciones | 4 460 | 1 792 | **59.8%** |
| jsonq (slice) | checks WHERE level=FAIL (de 400) | 17 637 | 24 | **99.9%** |
| sightreport (tabla) | report.json 400 checks → solo WARN/FAIL | 17 637 | 48 | **99.7%** |
| editpre (preflight) | validar un Edit en fichero de 120 fns | 3 553 | 15 | **99.6%** |
| read-guard (dedup) | 2ª lectura de un fichero idéntico | 962 | 0 | **100%** |

**Agregado sobre estos casos: 79 558 → 4 411 tok = 94.5% de ahorro.**

### Media por herramienta
| herramienta | ahorro medio |
|---|---:|
| read-guard | 100% |
| jsonq | 99.9% |
| sightreport | 99.7% |
| editpre | 99.6% |
| runq | 95.0% |
| img view | 89.8% |
| peek | 58.8% |

### Lecturas honestas
- **img** es el mayor ahorro por VOLUMEN (cada imagen cuesta miles de tokens; a más
  resolución, más ahorro: 77% en un render pequeño, 96% en foto de móvil). Es el 88% del
  gasto real según la auditoría → el ahorro con más impacto absoluto.
- **jsonq / sightreport / editpre** dan 99% porque el crudo es volcar/re-leer el fichero
  ENTERO (que es justo lo que pasa sin la tool). El % baja si la consulta devuelve un trozo
  grande; el ahorro es real cuando pides un slice pequeño de algo grande.
- **peek** es el más modesto (~59%): el esqueleto conserva TODAS las firmas de función, por
  diseño (para no perderte nada). Ahorra el cuerpo, no la estructura.
- **read-guard** ahorra el 100% de la relectura, pero solo cuando el fichero no cambió
  (si cambió, su hash cambia y deja pasar la lectura).

## Herramientas que NO ahorran contexto directamente (y por qué cuentan igual)

No todas las 13 CLIs son "compresores de contexto". Estas evitan **ciclos de reintento**
(comandos que fallan en Windows y te obligan a re-improvisar), que sí gastan tokens, pero
su ahorro no se mide como un ratio raw/tool:

- **pathcheck, envkv, waitfor, skillreload, ci-await**: reemplazan improvisación de shell
  (rituales de 2-3 comandos, validaciones, esperas) por un comando determinista. Ahorro =
  los tokens de los intentos fallidos que ya no ocurren (variable, no un %).
- **toktrack**: telemetría — mide el gasto, no lo cambia.
- **refprep**: prepara una foto de referencia (segmenta/recorta el sujeto); su ahorro de
  píxeles se comporta como `img` pero depende del recorte, no se benchmarkea como ratio fijo.
- **output-cap (hook)**: en PostToolUse la salida YA entró al contexto, así que NO la corta;
  es un AVISO que te empuja a envolver el próximo comando en `runq`. El ahorro se acredita
  a runq, no a él.

## Reproducir
```bash
python tests/bench_savings.py     # 0 tokens de IA, ~2 s
```
