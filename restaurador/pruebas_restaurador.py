"""Pruebas del restaurador único (restaurar.py).
Uso:  python -I -B pruebas_restaurador.py
Cada función que empieza con «prueba_» es una prueba; al final dice cuántas pasaron.
Solo usa piezas de desarrollo (orquestas con semilla menor de 100); escribe en una carpeta temporal.
"""
import json
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import numpy as np            # noqa: E402

import experimento as e       # noqa: E402
import explorador as ex       # noqa: E402
import orquesta               # noqa: E402
import ruido                  # noqa: E402
import restaurar as r         # noqa: E402

NOTAS = {}
HZ = 48000


def vieja_con_chasquidos(semilla=31, snr_db=15, segundos=8):
    """Una orquesta envejecida (con surco de entrada) y con chasquidos agregados. Devuelve
    (disco con chasquidos en enteros (n,1), lo que grabó el fonógrafo, cuántas muestras de surco)."""
    x = orquesta.tocar(semilla, segundos=segundos).astype(float)
    grabado, viejo, disco = ruido.envejecer(x, HZ, 40 + semilla, snr_db=snr_db)
    surco = len(disco) - len(x)
    disco = r.a_enteros(disco)[:, None]
    danado, _ = e.danar_chasquidos(disco, HZ)
    return danado, grabado, surco


def correr_cli(*args):
    return subprocess.run([sys.executable, "-I", "-B", str(AQUI / "restaurar.py"), *map(str, args)],
                          capture_output=True, text=True)


# ----------------------------------------------------------------------------- con verdad conocida

def prueba_mejora_con_verdad_conocida():
    """Con chasquidos y soplido de 15 dB: lo restaurado (sin inventar agudos) se parece más a lo que
    grabó el fonógrafo que lo dañado. Se mide la «SNR por pedacitos» (más alto = mejor)."""
    danado, grabado, surco = vieja_con_chasquidos()
    salida, _, informe = r.restaurar(danado, HZ, agudos="no")
    antes = ruido.snr_segmentos(grabado, danado[surco:, 0].astype(float))
    despues = ruido.snr_segmentos(grabado, salida[surco:, 0].astype(float))
    NOTAS["mejora_con_verdad_conocida"] = (f"antes {antes:.2f} dB -> después {despues:.2f} dB; surco "
                                           f"{informe['soplido']['surco_s']} s; huecos {informe['chasquidos']['huecos']}")
    assert despues > antes + 3, NOTAS["mejora_con_verdad_conocida"]


def prueba_cada_paso_ayuda():
    """Quitar los chasquidos ayuda, y bajar el soplido ayuda más (con verdad conocida)."""
    danado, grabado, surco = vieja_con_chasquidos(semilla=32)
    medir = lambda s: ruido.snr_segmentos(grabado, s[surco:, 0].astype(float))
    solo_chasquidos = r.restaurar(danado, HZ, agudos="no", soplido=False)[0]
    todo = r.restaurar(danado, HZ, agudos="no")[0]
    a, b, c = medir(danado), medir(solo_chasquidos), medir(todo)
    NOTAS["cada_paso_ayuda"] = f"dañado {a:.2f} -> sin chasquidos {b:.2f} -> y sin soplido {c:.2f} dB"
    assert a < b < c, NOTAS["cada_paso_ayuda"]


def prueba_agudos_no_dejan_peor_la_banda_baja():
    """Inventar agudos no cambia lo que hay debajo del corte (solo agrega arriba)."""
    danado, grabado, surco = vieja_con_chasquidos(semilla=33)
    sin = r.restaurar(danado, HZ, agudos="no")[0][:, 0].astype(float)
    con, _, informe = r.restaurar(danado, HZ, agudos="v2")
    corte = informe["agudos"]["por_canal"][0]["corte_hz"]
    abajo = lambda s: ruido.pasabajos(s, HZ, 0.7 * corte)
    diferencia = float(np.max(np.abs(abajo(con[:, 0].astype(float)) - abajo(sin))))
    NOTAS["agudos_no_dejan_peor_la_banda_baja"] = f"diferencia máxima abajo de 0,7·corte: {diferencia:.1f} (de 32768)"
    assert diferencia < 200, NOTAS["agudos_no_dejan_peor_la_banda_baja"]


def prueba_corte_a_mano_en_audio_sin_ruido():
    """Un audio SIN ruido y sin agudos: la medida automática del corte se pierde (lo pone muy arriba y no
    inventa nada); con --corte dado a mano sí inventa, y lo de abajo del corte no cambia."""
    x = orquesta.tocar(39, segundos=4).astype(float)
    limpio = r.a_enteros(ruido.pasabajos(x, HZ, 3000))[:, None]          # fonógrafo perfecto: sin soplido
    auto = r.restaurar(limpio, HZ, chasquidos=False)[2]["agudos"]["por_canal"][0]
    salida, _, inf = r.restaurar(limpio, HZ, chasquidos=False, corte_hz=3000)
    mano = inf["agudos"]["por_canal"][0]
    NOTAS["corte_a_mano_en_audio_sin_ruido"] = (f"automático: corte {auto['corte_hz']} Hz, inventado {auto['inventado_db']} dB; "
                                                f"a mano: corte {mano['corte_hz']} Hz, inventado {mano['inventado_db']} dB")
    assert mano["corte_hz"] == 3000 and mano["inventado_db"] > -40, NOTAS["corte_a_mano_en_audio_sin_ruido"]


# ----------------------------------------------------------------------------- casos extremos

def prueba_silencio():
    salida, _, informe = r.restaurar(np.zeros((3 * HZ, 1), dtype=np.int64), HZ)
    assert np.all(salida == 0), "del silencio salió sonido"
    assert informe["techo"]["bajado_db"] == 0.0


def prueba_audio_de_medio_segundo():
    x = r.a_enteros(3000 * np.sin(2 * np.pi * 440 * np.arange(HZ // 2) / HZ))[:, None]
    salida, _, _ = r.restaurar(x, HZ)
    assert salida.shape == x.shape, (salida.shape, x.shape)


def prueba_estereo():
    danado, _, _ = vieja_con_chasquidos(semilla=34, segundos=4)
    estereo = np.concatenate([danado, (danado * 0.5).astype(np.int64)], axis=1)
    salida, _, informe = r.restaurar(estereo, HZ)
    NOTAS["estereo"] = f"cortes por canal {informe['soplido']['corte_hz']}"
    assert salida.shape == estereo.shape and informe["canales"] == 2
    assert not np.array_equal(salida[:, 0], salida[:, 1])
    # el canal 2 es el 1 a la mitad de volumen: su corte debe ser el mismo (el volumen no cambia la música)
    c1, c2 = informe["soplido"]["corte_hz"]
    assert abs(c1 - c2) <= 0.02 * c1, f"cortes distintos con el mismo audio: {c1} y {c2}"


def prueba_techo_con_audio_saturado():
    """Un audio casi al tope, con picos entre muestras arriba de 0 dB: el restaurador baja el volumen."""
    k = np.arange(4 * HZ)
    x = r.a_enteros(32000 * np.sqrt(2) * np.sin(np.pi / 2 * k + np.pi / 4).clip(-0.707, 0.707))[:, None]
    salida, _, informe = r.restaurar(x, HZ, chasquidos=False, soplido=False, agudos="no")
    pico = float(np.max(np.abs(r.curva_entre_muestras(salida[:, 0] / 32768.0))))
    NOTAS["techo_con_audio_saturado"] = f"bajó {informe['techo']['bajado_db']} dB; pico entre muestras {pico:.3f}"
    assert informe["techo"]["bajado_db"] < 0 and pico <= r.TECHO + 0.002, NOTAS["techo_con_audio_saturado"]


def prueba_nunca_pasa_del_techo():
    danado, _, _ = vieja_con_chasquidos(semilla=35, segundos=4)
    fuerte = r.a_enteros(danado * 3.5)                            # bien fuerte, con saturación
    for agudos in ("no", "v2", "v4"):
        salida = r.restaurar(fuerte, HZ, agudos=agudos)[0]
        pico = float(np.max(np.abs(r.curva_entre_muestras(salida[:, 0] / 32768.0))))
        assert pico <= r.TECHO + 0.002, (agudos, pico)


def prueba_formatos_y_frecuencias():
    """flac a 96 kHz, mp3 a 44,1 kHz y wav de 24 bits: se leen, se pasan a 16 bits y a <= 48 kHz."""
    tono = "sine=frequency=440:duration=2"
    with tempfile.TemporaryDirectory() as carpeta:
        c = Path(carpeta)
        casos = {"a.flac": ["-ar", "96000"], "b.mp3": ["-ar", "44100"], "c.wav": ["-ar", "48000", "-c:a", "pcm_s24le"]}
        vistos = {}
        for nombre, extra in casos.items():
            subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "lavfi", "-i", tono, *extra,
                            str(c / nombre)], check=True)
            muestras, hz = r.leer(c / nombre)
            vistos[nombre] = hz
            assert hz <= r.TOPE_HZ and muestras.dtype == np.int64 and muestras.shape[0] > hz
        NOTAS["formatos_y_frecuencias"] = str(vistos)


def prueba_cli_escribe_informe_y_etapas():
    danado, _, _ = vieja_con_chasquidos(semilla=36, segundos=4)
    with tempfile.TemporaryDirectory() as carpeta:
        c = Path(carpeta)
        ex.escribir_wav(c / "entrada.wav", danado, HZ)
        res = correr_cli(c / "entrada.wav", c / "salida.wav", "--etapas", "--agudos", "v4")
        assert res.returncode == 0, res.stderr[-500:]
        informe = json.loads((c / "salida.informe.json").read_text(encoding="utf-8"))
        hechos = sorted(p.name for p in c.glob("salida*"))
        NOTAS["cli_escribe_informe_y_etapas"] = ", ".join(hechos)
        assert informe["agudos"]["version"] == "v4"
        for etapa in ("sin-chasquidos", "sin-soplido", "soplido-quitado", "agudos-inventados"):
            assert (c / f"salida.{etapa}.wav").exists(), etapa


def prueba_cli_rechaza_archivo_que_no_existe():
    with tempfile.TemporaryDirectory() as carpeta:
        res = correr_cli(Path(carpeta) / "no-existe.wav", Path(carpeta) / "s.wav")
        assert res.returncode != 0


def prueba_mas_de_dos_canales_se_mezclan_a_estereo():
    """Un FLAC 5.1 y un WAV de 4 canales: se leen mezclados a estéreo y queda un aviso."""
    tono = "sine=frequency=440:duration=2"
    with tempfile.TemporaryDirectory() as carpeta:
        c = Path(carpeta)
        for nombre, canales in (("cinco-uno.flac", "6"), ("cuatro.wav", "4")):
            subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "lavfi", "-i", tono,
                            "-ac", canales, "-ar", "48000", str(c / nombre)], check=True)
            r.AVISOS.clear()
            muestras, hz = r.leer(c / nombre)
            assert muestras.shape[1] == 2 and hz == 48000, (nombre, muestras.shape, hz)
            assert any("estéreo" in a for a in r.AVISOS), r.AVISOS
        res = correr_cli(c / "cinco-uno.flac", c / "salida.wav", "--agudos", "no")
        assert res.returncode == 0, res.stderr[-500:]
        assert "estéreo" in (c / "salida.informe.json").read_text(encoding="utf-8")


def prueba_cli_audio_muy_corto_da_mensaje_claro():
    """0, 1 y 3840 muestras: sale con un mensaje que se entiende, sin traza de Python."""
    with tempfile.TemporaryDirectory() as carpeta:
        c = Path(carpeta)
        for n in (0, 1, 3840):
            ex.escribir_wav(c / f"corto{n}.wav", np.full((n, 1), 100, dtype=np.int64), HZ)
            res = correr_cli(c / f"corto{n}.wav", c / f"salida{n}.wav")
            assert res.returncode != 0 and "muy pocas muestras" in res.stderr, (n, res.stderr[-300:])
            assert "Traceback" not in res.stderr and not (c / f"salida{n}.wav").exists(), n


def prueba_cli_no_pisa_archivos():
    """No escribe sobre la entrada, no reemplaza sin --forzar y revisa la salida ANTES de trabajar."""
    danado, _, _ = vieja_con_chasquidos(semilla=39, segundos=3)
    with tempfile.TemporaryDirectory() as carpeta:
        c = Path(carpeta)
        ex.escribir_wav(c / "entrada.wav", danado, HZ)
        original = (c / "entrada.wav").read_bytes()
        res = correr_cli(c / "entrada.wav", c / "entrada.wav", "--forzar")          # aun con --forzar: no
        assert res.returncode != 0 and (c / "entrada.wav").read_bytes() == original, res.stderr[-300:]
        (c / "ya-esta.wav").write_bytes(b"mio")
        res = correr_cli(c / "entrada.wav", c / "ya-esta.wav")
        assert res.returncode != 0 and (c / "ya-esta.wav").read_bytes() == b"mio" and "--forzar" in res.stderr
        (c / "carpeta.wav").mkdir()
        t0 = time.time()
        res = correr_cli(c / "entrada.wav", c / "carpeta.wav")
        assert res.returncode != 0 and "carpeta" in res.stderr and time.time() - t0 < 10, res.stderr[-300:]
        res = correr_cli(c / "entrada.wav", c / "salida.mp3")
        assert res.returncode != 0 and ".wav" in res.stderr and not (c / "salida.mp3").exists()
        res = correr_cli(c / "entrada.wav", c / "ya-esta.wav", "--forzar", "--agudos", "no")
        assert res.returncode == 0 and (c / "ya-esta.wav").read_bytes()[:4] == b"RIFF", res.stderr[-300:]
        assert "Traceback" not in res.stderr


def prueba_cli_corte_fuera_de_rango_da_mensaje_claro():
    with tempfile.TemporaryDirectory() as carpeta:
        c = Path(carpeta)
        ex.escribir_wav(c / "e.wav", r.a_enteros(3000 * np.sin(np.arange(HZ) * 0.05))[:, None], HZ)
        for valor in ("0", "-500", "nan", "inf", "500000"):
            res = correr_cli(c / "e.wav", c / "s.wav", "--corte", valor)
            assert res.returncode != 0 and "--corte" in res.stderr and "Traceback" not in res.stderr, valor


def prueba_relleno_con_ventana_toda_danada():
    import relleno_v3
    y = relleno_v3.rellenar_huecos_v3(np.zeros(600), np.ones(600, dtype=bool))
    y = y[0] if isinstance(y, tuple) else y
    assert np.all(np.isfinite(y)) and len(y) == 600


def prueba_lo_mismo_dos_veces():
    danado, _, _ = vieja_con_chasquidos(semilla=37, segundos=3)
    a, b = r.restaurar(danado, HZ)[0], r.restaurar(danado, HZ)[0]
    assert np.array_equal(a, b), "dos corridas dieron distinto"


def prueba_rapidez():
    """10 s de orquesta más 2 s de surco (12 s de audio): no más de 30 s de trabajo.
    El tope se midió en una laptop modesta; en un equipo muy lento o ocupado podría fallar sin que haya error."""
    danado, _, _ = vieja_con_chasquidos(semilla=38, segundos=10)
    t0 = time.time()
    r.restaurar(danado, HZ)
    s = time.time() - t0
    NOTAS["rapidez"] = f"{s:.1f} s para 12 s de audio"
    assert s < 30, NOTAS["rapidez"]


# ----------------------------------------------------------------------------- el corredor

if __name__ == "__main__":
    pruebas = [(n, f) for n, f in globals().items() if n.startswith("prueba_") and callable(f)]
    bien = 0
    inicio = time.perf_counter()
    for nombre, prueba in pruebas:
        corto, t0 = nombre[len("prueba_"):], time.perf_counter()
        try:
            prueba()
            etiqueta = "OK"
            bien += 1
        except AssertionError as fallo:
            etiqueta = f"FALLA  {fallo}"
        except Exception:
            etiqueta = "ERROR  " + traceback.format_exc(limit=2).strip().splitlines()[-1]
        print(f"{etiqueta[:5]:6s} {corto:40s} {time.perf_counter() - t0:6.1f} s   {NOTAS.get(corto, '')}"
              + ("" if etiqueta == "OK" else f"\n       {etiqueta}"), flush=True)
    print(f"\n{bien} de {len(pruebas)} pruebas pasaron en {time.perf_counter() - inicio:.0f} s.")
    sys.exit(0 if bien == len(pruebas) else 1)
