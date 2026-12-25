#!/usr/bin/env python3
"""Genera los dos ejemplos que el manuscrito invita a comprobar a mano.

  evidencia/datos/ejemplo_4_bits.csv      la receta F paso a paso, en números pequeños
  evidencia/datos/ejemplo_prediccion.csv  ocho muestras guardadas por diferencias

Usa las mismas definiciones que el núcleo (F, ZigZag y longitud de un código
Rice) y comprueba sus propiedades antes de escribir. Si algo no se cumple, falla.
SPDX-License-Identifier: Apache-2.0
"""
from __future__ import annotations

import csv
from pathlib import Path

DATOS = Path(__file__).resolve().parents[1] / "evidencia" / "datos"
MUESTRAS = (1000, 1003, 1005, 1006, 1006, 1005, 1003, 1000)
K_RICE, BITS_PCM = 1, 16


def receta(a: int, c: int, k: int) -> list[dict[str, object]]:
    """Todos los números de 0 a 2^k - 1 con cada paso intermedio de F."""
    m = 1 << k

    def f(h: int) -> int:
        return ((a * h + c) % m) ^ (h >> 1)

    sale = [f(h) for h in range(m)]
    return [{"mapa": f"F_{{{a},{c}}}", "k": k, "h": h, "h_binario": f"{h:0{k}b}",
             "antes_del_reloj": a * h + c, "en_el_reloj": (a * h + c) % m,
             "en_el_reloj_binario": f"{(a * h + c) % m:0{k}b}", "mitad": h >> 1, "mitad_binario": f"{h >> 1:0{k}b}",
             "F": sale[h], "F_binario": f"{sale[h]:0{k}b}", "espejo": m - 1 - h, "F_espejo": sale[m - 1 - h],
             "distancia": abs(sale[h] - sale[m - 1 - h]), "veces_que_sale_F": sale.count(sale[h])}
            for h in range(m)]


def prediccion() -> list[dict[str, object]]:
    """Predictor «igual a la anterior», ZigZag y longitud de un código Rice: q + 1 + k bits."""
    r: list[dict[str, object]] = [{"i": 0, "muestra": MUESTRAS[0], "adivinanza": "NA", "fallo": "NA", "zigzag": "NA",
                                   "bits_guardados": BITS_PCM, "bits_pcm": BITS_PCM}]
    for i in range(1, len(MUESTRAS)):
        e = MUESTRAS[i] - MUESTRAS[i - 1]
        u = 2 * e if e >= 0 else -2 * e - 1
        r.append({"i": i, "muestra": MUESTRAS[i], "adivinanza": MUESTRAS[i - 1], "fallo": e, "zigzag": u,
                  "bits_guardados": (u >> K_RICE) + 1 + K_RICE, "bits_pcm": BITS_PCM})
    return r


def escribe(nombre: str, filas: list[dict[str, object]]) -> None:
    with (DATOS / nombre).open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, list(filas[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(filas)
    print(f"  -> evidencia/datos/{nombre} ({len(filas)} filas)")


def main() -> int:
    buena, mala, pred = receta(3, 1, 4), receta(5, 0, 3), prediccion()
    if sorted(x["F"] for x in buena) != list(range(16)):  # type: ignore[type-var]
        raise SystemExit("la receta 3h + 1 no da 16 resultados distintos")
    if {x["distancia"] for x in buena} != {8}:
        raise SystemExit("un número y su espejo no quedan a 8")
    if mala[0]["F"] != mala[7]["F"]:
        raise SystemExit("la receta 5h no repite el resultado de 0 y 7")
    acum = MUESTRAS[0]
    for x in pred[1:]:
        acum += x["fallo"]  # type: ignore[operator]
        if acum != x["muestra"]:
            raise SystemExit("las diferencias no reconstruyen la muestra")
    escribe("ejemplo_4_bits.csv", buena + mala)
    escribe("ejemplo_prediccion.csv", pred)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
