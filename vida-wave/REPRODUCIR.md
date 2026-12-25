# Cómo reproducir VIDA-Wave v1.0.0

## Requisitos

- Python 3.10 o posterior, y GCC o Clang. En Windows, MinGW-w64 o llvm-mingw.
- Lean mediante [elan](https://github.com/leanprover/elan). La versión 4.37.1 se instala sola según `lean/lean-toolchain`. Si `lake` no se encuentra, agrega elan a la ruta: `export PATH="$HOME/.elan/bin:$PATH"`.
- `matplotlib` para las figuras, `pdflatex` con `bibtex` para el manuscrito, y Chrome o Chromium para el paper de cuatro páginas.

## Tres comandos

Desde la carpeta `vida-wave/`:

```bash
# 1. Comprobar que lo descargado está íntegro (hazlo ANTES de medir)
sha256sum -c evidencia/informes/PREDICCIONES-SELLADAS.sha256 && sha256sum -c MANIFEST.sha256

# 2. Compilar, auditar, probar, medir, verificar en Lean y evaluar P1-P6
python3 scripts/build_and_verify.py

# 3. Figuras, manuscrito, paper y auditoría de cifras
python3 scripts/generar_figuras.py && python3 scripts/construir_manuscrito.py --pdf && python3 scripts/construir_paper.py --pdf && python3 scripts/auditar_cifras.py
```

## Qué esperar

- El comando 2 tarda entre uno y cuatro minutos y **reescribe** `evidencia/datos/`. Los conteos, los errores y las tasas en bps deben salir iguales con el mismo compilador. Los tiempos cambian en cada equipo.
- Por eso, después del comando 2, `MANIFEST.sha256` ya no coincide. Para volver a los datos publicados usa `git checkout -- .` si clonaste el repositorio, o descomprime otra vez el paquete. Para sellar tus propias mediciones usa `python3 scripts/sellar_paquete.py`.
- El manuscrito se regenera con tus números. No hay que copiar cifras a mano.
- Si tu procesador no tiene AVX2 (procesadores antiguos y algunas máquinas virtuales), el script lo detecta y mide solo las rutas escalar y SWAR. P2 y P5 salen FALLA, porque el prerregistro exige medir también AVX2; lo demás es comparable. Con `make`, usa `make VIDA_ENABLE_AVX2=0 test`.
- Sin sanitizadores (por ejemplo, con MinGW GCC) P1 sale FALLA, porque el prerregistro los exige. llvm-mingw sí los trae, pero no lo hemos probado; en Windows solo se verificó MinGW GCC bajo Wine.

## Por partes

| Qué | Comando |
| :-- | :-- |
| Verlo funcionar en una pantalla | `make ejemplo` |
| Los ejemplos para comprobar a mano | `python3 scripts/ejemplo_papel_y_lapiz.py` |
| Núcleo freestanding | `make kernel-obj` |
| Auditoría binaria del núcleo | `make audit-kernel` |
| Pruebas con ASan y UBSan | `make test` |
| Rendimiento | `make bench` |
| Pruebas formales | `cd lean && lake build` |
| Segunda pasada con el núcleo de Lean | `cd lean && lake env leanchecker CaracterizacionF LiftingExacto ZigZag VidaWave` |
| Solo la evaluación P1-P6 | `python3 scripts/evaluar_prerregistro.py` |
| Batería de extremo a extremo | `python3 tests/e2e/run_e2e.py` |

La batería de extremo a extremo necesita además git, `latexmk`, `chktex` y Poppler, y que `lean` y `lake` estén en `/usr/local/bin` o `/usr/bin`:

```bash
elan default leanprover/lean4:v4.37.1
sudo ln -s "$HOME/.elan/bin/lean" "$HOME/.elan/bin/lake" /usr/local/bin/
```
