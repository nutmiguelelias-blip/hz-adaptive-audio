"""Pruebas de huecos_ia.py que NO necesitan los modelos (rápidas).
Para probar la cuenta de «pegar», se usa un modelo FALSO que devuelve la verdad: si lo pegado no se
parece a la verdad, el error es nuestro (alineación, cambio de frecuencia), no del modelo.
Uso: python -I -B pruebas_huecos_ia.py"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import numpy as np            # noqa: E402
import huecos_ia as hi        # noqa: E402

HZ = 44100


def musica(segundos=4.0, semilla=1):
    """Acordes de senos debajo de 5 kHz (para que bajar a 22 kHz no pierda nada)."""
    r = np.random.default_rng(semilla)
    t = np.arange(int(segundos * HZ)) / HZ
    x = sum(r.uniform(0.3, 1) * np.sin(2 * np.pi * f * t + r.uniform(0, 6)) for f in (220, 330, 554, 880, 1760, 3300))
    return np.round(x / np.abs(x).max() * 8000).astype(np.int64)


def snr(verdad, otra):
    return 10 * np.log10(np.sum(verdad.astype(float) ** 2) / max(np.sum((verdad - otra).astype(float) ** 2), 1e-9))


def modelo_falso(verdades):
    """Reemplaza a huecos_ia._correr: escribe salidas «perfectas» con la verdad conocida."""
    def correr(orden, entorno, bitacora):
        carpeta = Path(orden[3])
        pad = int(hi.RELLENO_S * HZ)
        if "moliner_rellenar.py" in orden[2]:
            for e in carpeta.glob("*.moliner-entrada.npz"):
                k = int(e.name[:2])
                with np.load(e) as d:
                    v0 = int(d["v0"])
                corto = hi.cambiar_hz(np.pad(verdades[k], pad).astype(float), HZ, hi.HZ_MOLINER)
                np.savez(carpeta / e.name.replace("entrada", "salida"), pred=corto[v0:v0 + hi.LARGO_MOLINER] / 32768.0, v0=v0)
        else:
            for c in json.loads((carpeta / "casos.json").read_text(encoding="utf-8")):
                k = int(c["grabacion"]); largo = 300 * 320
                alto = hi.cambiar_hz(np.pad(verdades[k], pad).astype(float), HZ, hi.HZ_AIDD)
                ini = int(c["inicio"] * hi.HZ_AIDD / HZ) - largo // 2
                np.savez(carpeta / f"{c['caso']}.aidd-salida.npz", pred=alto[ini:ini + largo] / 32768.0,
                         inicio_24k=ini)
        bitacora.write_text("falso", encoding="utf-8")
    return correr


def prueba_encuentra_solo_los_cortes():
    x = musica()
    x[:2000] = 0                                     # ceros al principio: silencio del archivo, NO corte
    x[int(1.0 * HZ):int(1.0 * HZ) + 88] = 0          # 2 ms: muy corto (eso es de los chasquidos)
    x[int(1.5 * HZ):int(1.5 * HZ) + 4410] = 0        # 100 ms: SÍ
    x[int(2.5 * HZ):int(2.5 * HZ) + 8820] = 0        # 200 ms: SÍ
    x[int(3.2 * HZ):int(3.2 * HZ) + 22050] = 0       # 500 ms ... pero
    alrededor = np.s_[int(3.2 * HZ) - 6000:int(3.2 * HZ) + 22050 + 6000]
    x[alrededor] = np.round(x[alrededor] * 0.002)    # ... con música casi apagada alrededor: pausa, NO corte
    x[int(3.2 * HZ):int(3.2 * HZ) + 22050] = 0
    cortes = hi.buscar_cortes(x, HZ)
    assert cortes == [(int(1.5 * HZ), 4410), (int(2.5 * HZ), 8820)], cortes
    assert [hi.elegir(n, HZ, "auto") for _, n in cortes] == ["moliner", "aidd"]
    return f"{len(cortes)} cortes (de 5 tramos de ceros)"


def prueba_sin_cortes_no_cambia_nada():
    x = musica()[:, None]
    y, inf = hi.rellenar(x, HZ, "auto", avisar=lambda *_: None)
    assert np.array_equal(x, y) and inf["cortes"] == []
    return "igual"


def prueba_pegado_alineado_con_modelo_falso():
    verdades = [musica(semilla=2), musica(semilla=3)]
    x = np.stack(verdades, axis=1).copy()
    c1, n1 = int(1.5 * HZ), 2205                     # 50 ms -> Moliner
    c2, n2 = int(2.6 * HZ), 13230                    # 300 ms -> AIDD
    x[c1:c1 + n1, 0] = 0
    x[c2:c2 + n2, 1] = 0
    antes = set(Path(tempfile.gettempdir()).glob("huecos-ia-*"))
    original, revisar = hi._correr, hi._faltan_modelos
    hi._correr = modelo_falso(verdades)
    hi._faltan_modelos = lambda cuales: []           # modelo falso: no hacen falta los modelos de verdad
    try:
        y, inf = hi.rellenar(x, HZ, "auto", avisar=lambda *_: None)
    finally:
        hi._correr, hi._faltan_modelos = original, revisar
    s1 = snr(verdades[0][c1:c1 + n1], y[c1:c1 + n1, 0])
    s2 = snr(verdades[1][c2:c2 + n2], y[c2:c2 + n2, 1])
    fuera = np.array_equal(np.delete(y[:, 0], np.s_[c1:c1 + n1]), np.delete(x[:, 0], np.s_[c1:c1 + n1]))
    assert [c["modelo"] for c in inf["cortes"]] == ["moliner", "aidd"], inf
    assert s1 > 30 and s2 > 30, (s1, s2)             # si la alineación fallara por 1 muestra, caería mucho
    assert fuera, "se tocó audio fuera del corte"
    sobran = set(Path(tempfile.gettempdir()).glob("huecos-ia-*")) - antes
    assert not sobran, f"quedó la carpeta temporal: {sobran}"        # en Windows, un .npz abierto la dejaba
    return f"SNR moliner {s1:.1f} dB, aidd {s2:.1f} dB; fuera del corte intacto"


def prueba_modelos_con_ruta_relativa():
    """MODELOS_HUECOS relativa se vuelve absoluta al cargar: los modelos corren desde OTRA carpeta actual."""
    with tempfile.TemporaryDirectory() as carpeta:
        entorno = dict(os.environ, MODELOS_HUECOS="mis-modelos", PYTHON_MOLINER="entorno/python.exe")
        codigo = ("import sys; sys.path.insert(0, sys.argv[1]); import huecos_ia as hi; "
                  "print(hi.MODELOS); print(hi.PESOS_MOLINER); print(hi.PY_MOLINER)")
        r = subprocess.run([sys.executable, "-I", "-B", "-c", codigo, str(AQUI)], cwd=carpeta, env=entorno,
                           capture_output=True, text=True, check=True)
        modelos, pesos, py = (Path(x) for x in r.stdout.splitlines())
        esperado = (Path(carpeta) / "mis-modelos").resolve()
        assert modelos == esperado and pesos.is_absolute() and py.is_absolute(), r.stdout
        assert py == (Path(carpeta) / "entorno" / "python.exe").resolve(), py
    return "rutas absolutas"


def prueba_faltan_modelos_da_error_claro():
    x = musica(); x[int(1.5 * HZ):int(1.5 * HZ) + 4410] = 0
    antes = hi.PY_MOLINER
    hi.PY_MOLINER = Path(tempfile.gettempdir()) / "no-existe-huecos-ia" / "python.exe"
    try:
        hi.rellenar(x[:, None], HZ, "moliner", avisar=lambda *_: None)
    except SystemExit as e:
        assert "Faltan archivos" in str(e)
        return "avisa"
    finally:
        hi.PY_MOLINER = antes
    raise AssertionError("no avisó")


if __name__ == "__main__":
    malas = 0
    for nombre, f in list(globals().items()):
        if nombre.startswith("prueba_"):
            try:
                print("OK  ", nombre, "-", f())
            except Exception as e:      # noqa: BLE001
                malas += 1
                print("MAL ", nombre, "-", repr(e))
    print("todas bien" if not malas else f"{malas} mal")
    sys.exit(1 if malas else 0)
