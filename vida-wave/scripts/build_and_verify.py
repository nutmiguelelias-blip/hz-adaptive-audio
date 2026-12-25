#!/usr/bin/env python3
"""Compila, audita y mide VIDA-Wave; escribe los CSV crudos en evidencia/datos/.

Linux y Windows (gcc, clang, llvm-mingw). Solo biblioteca estándar de Python.
No necesita make. Uso típico:

    python3 scripts/build_and_verify.py            # todo
    python3 scripts/build_and_verify.py --cc clang # otro compilador
    python3 scripts/build_and_verify.py --sin-lean # sin la parte formal
    python3 scripts/build_and_verify.py --sin-avx2 # solo las rutas escalar y SWAR

SPDX-License-Identifier: Apache-2.0
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "tests" / "e2e"))
sys.path.insert(0, str(RAIZ / "scripts"))
sys.dont_write_bytecode = True
import e2e_py_common as C  # noqa: E402
import ejemplo_papel_y_lapiz  # noqa: E402
import evaluar_prerregistro as EV  # noqa: E402
import mutar_nucleo  # noqa: E402

DATOS = RAIZ / "evidencia" / "datos"
INFORMES = RAIZ / "evidencia" / "informes"
AVISOS = ["-Wall", "-Wextra", "-Werror", "-Wconversion", "-Wshadow"]
SIN_FPU = ["-mgeneral-regs-only", "-mno-sse", "-mno-sse2", "-mno-mmx", "-mno-avx", "-mno-avx2",
           "-mno-80387", "-mno-fp-ret-in-387"]
SAN = ["-O1", "-g", "-fno-omit-frame-pointer", "-fsanitize=undefined,address", "-fno-sanitize-recover=all"]
INC = ["-D_POSIX_C_SOURCE=200809L", "-D__USE_MINGW_ANSI_STDIO=1", "-Iinclude", "-Itests", "-Itests/e2e"]
MODULOS = ("CaracterizacionF", "LiftingExacto", "ZigZag")


class Error(RuntimeError):
    pass


def corre(cmd: list[str], cwd: Path = RAIZ, env: dict[str, str] | None = None, ok: bool = True,
          timeout: int = 1800) -> subprocess.CompletedProcess[str]:
    p = subprocess.run([str(c) for c in cmd], cwd=cwd, env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    if ok and p.returncode != 0:
        raise Error(f"falló ({p.returncode}): {' '.join(map(str, cmd))}\n{p.stdout[-1500:]}\n{p.stderr[-3000:]}")
    return p


def escribe(nombre: str, cab: list[str], filas: list[list[object]]) -> None:
    with (DATOS / nombre).open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(cab)
        w.writerows(filas)
    print(f"  -> evidencia/datos/{nombre} ({len(filas)} filas)")


class Cadena:
    """Una cadena de compilación concreta y su directorio de objetos."""

    def __init__(self, cc: str, lanzador: list[str] | None = None) -> None:
        self.cc = cc
        self.lanzador = lanzador or []
        self.dir = RAIZ / "build" / "verif" / re.sub(r"[^\w.-]", "_", Path(cc).name)
        self.dir.mkdir(parents=True, exist_ok=True)
        macros = subprocess.run([cc, "-dM", "-E", "-"], input="", capture_output=True, text=True, check=True).stdout
        self.clang = "__clang__" in macros
        self.windows = "_WIN32" in macros
        self.x86 = "__x86_64__" in macros
        self.avx2 = self.x86  # main() lo corrige según el procesador que ejecuta las pruebas
        self.version = corre([cc, "--version"]).stdout.splitlines()[0].strip()
        self.destino = corre([cc, "-dumpmachine"]).stdout.strip()
        pre = "x86_64-w64-mingw32-" if self.windows and shutil.which("x86_64-w64-mingw32-nm") else ""
        self.nm = shutil.which(pre + "nm") or shutil.which("llvm-nm") or "nm"
        self.objdump = shutil.which(pre + "objdump") or shutil.which("llvm-objdump") or "objdump"
        self.exe = ".exe" if self.windows else ""

    def base(self) -> list[str]:
        f = ["-std=c11", "-ffreestanding", "-fno-builtin", *AVISOS, "-Iinclude"]
        if self.x86:
            f.append("-mno-red-zone")
        if not self.clang:
            f.append("-fno-tree-loop-distribute-patterns")
        return f

    def pila(self) -> list[str]:
        return ["-fstack-usage", "-Wframe-larger-than=512" if self.clang else "-Wstack-usage=512"]

    def nucleo(self, modo: str) -> tuple[list[Path], int]:
        """Compila los dos objetos; devuelve rutas y número de advertencias."""
        objs, avisos = [], 0
        for src, extra in (("vida_wave.c", SIN_FPU if self.x86 else []),
                           ("vida_wave_avx2.c", ["-mavx2", "-DVIDA_ENABLE_AVX2=1"] if self.avx2
                            else SIN_FPU if self.x86 else [])):
            o = self.dir / f"{modo}_{Path(src).stem}.o"
            op = SAN if modo == "san" else ["-O2", *self.pila()]
            orden = [self.cc, *op, *self.base(), *extra, "-c", f"src/{src}", "-o", str(o)]
            # Primero sin -Werror, para contar advertencias de verdad; luego estricto.
            avisos += corre([x for x in orden if x != "-Werror"]).stderr.count("warning:")
            corre(orden)
            objs.append(o)
        return objs, avisos

    def enlaza(self, modo: str, nombre: str, fuente: str, objs: list[Path]) -> Path:
        out = self.dir / f"{modo}_{nombre}{self.exe}"
        op = [*SAN, "-DVIDA_SANITIZED"] if modo == "san" else ["-O2"]
        corre([self.cc, *op, "-std=c11", *AVISOS, *INC, fuente, *map(str, objs), "-lm",
               *(["-static", "-lpthread"] if self.windows and modo != "san" else []), "-o", str(out)])
        return out

    def ejecuta(self, exe: Path, *args: str, ok: bool = True) -> subprocess.CompletedProcess[str]:
        env = {**os.environ, "UBSAN_OPTIONS": "print_stacktrace=1"}
        if sys.platform.startswith("linux"):  # LeakSanitizer no existe en Windows
            env["ASAN_OPTIONS"] = "detect_leaks=1"
        if self.lanzador:  # Wine aborta con algunas variables heredadas: entorno mínimo
            env = {"HOME": str(Path.home()), "PATH": "/usr/bin:/bin", "WINEDEBUG": "-all",
                   "WINEPREFIX": str(RAIZ / "build" / "wine")}
        return corre([*self.lanzador, str(exe), *args], env=env, ok=ok)

    def funciona(self) -> bool:
        """¿Se puede ejecutar aquí un programa vacío compilado por esta cadena?"""
        t = self.dir / "vacio.c"
        t.write_text("int main(void){return 0;}\n", encoding="utf-8")
        e = self.dir / f"vacio{self.exe}"
        corre([self.cc, str(t), "-o", str(e)])
        return self.ejecuta(e, ok=False).returncode == 0

    def procesador_con_avx2(self) -> bool:
        """Que el compilador sepa generar AVX2 no basta: se le pregunta al procesador con un programa."""
        if not self.x86:
            return False
        t = self.dir / "sonda_avx2.c"
        t.write_text('int main(void){__builtin_cpu_init();return __builtin_cpu_supports("avx2")?0:3;}\n', encoding="utf-8")
        e = self.dir / f"sonda_avx2{self.exe}"
        return (corre([self.cc, str(t), "-o", str(e)], ok=False).returncode == 0
                and self.ejecuta(e, ok=False).returncode == 0)

    def sanitiza(self) -> bool:
        """¿Compila Y ejecuta con ASan+UBSan? (mingw-gcc no trae ASan; llvm-mingw sí)."""
        t = self.dir / "sonda.c"
        t.write_text("int main(void){return 0;}\n", encoding="utf-8")
        e = self.dir / f"sonda{self.exe}"
        return (corre([self.cc, *SAN, str(t), "-o", str(e)], ok=False).returncode == 0
                and self.ejecuta(e, ok=False).returncode == 0)

    def audita(self, objs: list[Path], avisos: int) -> list[list[object]]:
        filas = []
        for o, nom in zip(objs, ("vida_wave.o", "vida_wave_avx2.o")):
            undef = [x for x in corre([self.nm, "-u", str(o)]).stdout.splitlines() if x.strip()]
            dis = corre([self.objdump, "-d", "--no-show-raw-insn", str(o)]).stdout
            tot, malas = 0, 0
            for ln in dis.splitlines():
                m = re.match(r"^\s*[0-9a-f]+:\s+(\S.*)$", ln)
                if not m:
                    continue
                tk = re.sub(r"<[^>]*>|#.*$", "", m.group(1)).split()
                while tk and tk[0].lower() in C._X86_PREFIXES:
                    tk.pop(0)
                if not tk:
                    continue
                tot += 1
                malas += bool(C._RE_FORBIDDEN_REGS.search(" ".join(tk[1:])) or C._RE_X87_MNEM.match(tk[0])
                              or C._RE_VEX_SIMD_MNEM.match(tk[0]) or C._RE_SIMD_SUFFIX_MNEM.match(tk[0]))
            su = [x.split("\t") for x in o.with_suffix(".su").read_text(encoding="utf-8").splitlines() if x.strip()]
            filas.append([nom, self.version, self.destino, tot, malas, len(undef), len(su),
                          max(int(x[1]) for x in su), sum(x[2].strip() != "static" for x in su), avisos])
        return filas


def sello() -> None:
    linea = (INFORMES / "PREDICCIONES-SELLADAS.sha256").read_text(encoding="utf-8").split()
    h = hashlib.sha256((INFORMES / "PREDICCIONES-SELLADAS.md").read_bytes()).hexdigest()
    if h != EV.SELLO or linea[0] != h:
        raise Error("el prerregistro sellado no coincide con su huella; se aborta")
    print(f"[1/7] Sello del prerregistro intacto: {h[:16]}...")


def mutante(cad: Cadena) -> Path:
    d = cad.dir / "vida_wave_mutada.c"
    d.write_text(mutar_nucleo.muta((RAIZ / "src" / "vida_wave.c").read_text(encoding="utf-8")),
                 encoding="utf-8", newline="\n")
    return d


def entorno(cad: Cadena) -> None:
    cpu, nucleos = platform.processor() or "desconocido", os.cpu_count()
    info = Path("/proc/cpuinfo")
    modelo = ""
    if info.is_file():
        txt = info.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"model name\s*:\s*(.+)", txt)
        cpu = m.group(1).strip() if m else cpu
        fam = [re.search(rf"^{k}\s*:\s*(\d+)", txt, re.M) for k in ("cpu family", "model", "stepping")]
        modelo = "/".join(x.group(1) if x else "?" for x in fam)
        virt = "si" if re.search(r"^flags.*\bhypervisor\b", txt, re.M) else "no"
    else:
        virt = "desconocido"
    so = platform.platform()
    osr = Path("/etc/os-release")
    if osr.is_file():
        m = re.search(r'PRETTY_NAME="([^"]+)"', osr.read_text(encoding="utf-8"))
        so = m.group(1) if m else so
    escribe("entorno.csv", ["clave", "valor"], [
        ["fecha_utc", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")],
        ["sistema_operativo", so], ["arquitectura", platform.machine()], ["cpu", cpu],
        ["cpu_familia/modelo/stepping", modelo or "NA"], ["vcpus", nucleos], ["maquina_virtual", virt],
        ["compilador_primario", cad.version], ["python", platform.python_version()],
        ["cpu_registrada_en_prerregistro", "Intel Xeon Haswell-EP @ 2.30 GHz (4 vCPU KVM)"]])


def experimentos(cad: Cadena) -> None:
    print(f"[2/7] Núcleo freestanding con {cad.version}")
    # Se borran antes de medir: un CSV viejo nunca puede pasar por nuevo.
    for viejo in [*DATOS.glob("test*.csv"), *DATOS.glob("exploratorio_*.csv"), DATOS / "auditoria_kernel.csv"]:
        viejo.unlink(missing_ok=True)
    objs, avisos = cad.nucleo("o2")
    aud = cad.audita(objs, avisos)
    con_san = cad.sanitiza()
    modo = "san" if con_san else "o2"
    print(f"[3/7] Tests 1-4 y 6 ({'ASan+UBSan' if con_san else 'SIN sanitizadores: no disponibles aquí'})")
    so = cad.nucleo("san")[0] if con_san else objs
    filas_san = []
    for nom, fuente, ob in (("suite", "tests/test_vidawave_suite.c", so),
                            ("bist_mutante", "tests/test_bist_mutante.c", [mutante(cad), so[1]]),
                            ("unitarias", "tests/test_kernel_unit.c", so)):
        exe = cad.enlaza(modo, nom, fuente, ob)
        p = cad.ejecuta(exe, *(() if nom == "unitarias" else (str(DATOS),)), ok=False)
        txt = p.stdout + p.stderr
        ub, asa = txt.count("runtime error:"), txt.count("ERROR: AddressSanitizer") + txt.count("ERROR: LeakSanitizer")
        print(f"      {nom}: salida {p.returncode}, ubsan={ub}, asan={asa}")
        if p.returncode != 0:
            print(txt[-2500:])
        if con_san:
            filas_san.append([f"sanitizadores_{nom}", "NA", "NA", "NA", "NA", "NA", "NA", "NA", "NA", "NA",
                              int(p.returncode != 0), "NA", "NA", "NA", "NA", ub, asa])
    with (DATOS / "test1_exactitud.csv").open("a", encoding="utf-8", newline="") as fh:
        csv.writer(fh, lineterminator="\n").writerows(filas_san)
    p = cad.ejecuta(cad.enlaza("o2", "hola_vida", "ejemplos/hola_vida.c", objs), ok=False)
    if p.returncode != 0 or p.stdout.strip() not in (RAIZ / "README.md").read_text(encoding="utf-8"):
        raise Error(f"ejemplos/hola_vida.c no imprime lo que promete el README:\n{p.stdout}{p.stderr}")
    print("      ejemplo del README: misma salida")
    print("[4/7] Test 5: rendimiento y huella (-O2, sin sanitizadores)")
    p = cad.ejecuta(cad.enlaza("o2", "bench", "bench/bench_vidawave.c", objs), str(DATOS), ok=False)
    print("\n".join("    " + x for x in p.stdout.splitlines()))
    if p.returncode != 0:
        raise Error(f"el benchmark terminó con {p.returncode}: {p.stderr[-1500:]}")
    escribe("auditoria_kernel.csv", ["objeto", "compilador", "destino", "instrucciones", "fpu_simd_x87_insns",
                                     "undefined_libc_symbols", "funciones", "max_stack_bytes",
                                     "funciones_no_static", "advertencias"], aud)


def compatibilidad(principal: Cadena) -> None:
    """Repite núcleo + batería en release con los demás compiladores presentes."""
    print("[5/7] Otras cadenas de compilación disponibles")
    filas: list[list[object]] = []
    wine = shutil.which("wine") or shutil.which("wine64")
    cand = [("gcc", None), ("clang", None), ("x86_64-w64-mingw32-gcc", [wine] if wine else None),
            ("x86_64-w64-mingw32-clang", [wine] if wine else None)]
    for cc, lz in cand:
        if shutil.which(cc) is None:
            continue
        c = Cadena(cc, None if os.name == "nt" else lz)
        c.avx2 = c.x86 and principal.avx2  # mismo procesador
        nativo = os.name == "nt" or not c.windows
        try:
            objs, av = c.nucleo("o2")
            a = c.audita(objs, av)
            suite = c.enlaza("o2", "suite", "tests/test_vidawave_suite.c", objs)
            mut = c.enlaza("o2", "bist_mutante", "tests/test_bist_mutante.c", [mutante(c), objs[1]])
            # Un Wine averiado haría parecer rota la batería: se prueba antes con un programa vacío.
            if not nativo and lz and not c.funciona():
                lz = None
            ban = c.enlaza("o2", "bench", "bench/bench_vidawave.c", objs)
            if nativo or lz:
                r = [str(c.ejecuta(x, ok=False).returncode) for x in (suite, mut, ban)]
            else:
                r = ["no_ejecutado"] * 3
            como = "nativo" if nativo else ("wine" if lz else "solo_compilado")
            filas.append([cc, c.version, c.destino, "si", av, a[0][4], a[0][5], a[1][5],
                          max(a[0][7], a[1][7]), a[0][8] + a[1][8], como, *r])
        except Error as exc:
            print(f"      {cc}: {str(exc)[:900]}")
            filas.append([cc, c.version, c.destino, "no", *["NA"] * 10])
        print("      " + " | ".join(map(str, filas[-1])))
    escribe("compatibilidad_compiladores.csv",
            ["compilador", "version", "destino", "compila_estricto", "advertencias", "fpu_simd_nucleo",
             "simbolos_indefinidos_nucleo", "simbolos_indefinidos_avx2", "max_stack_bytes", "funciones_no_static",
             "ejecucion", "salida_suite", "salida_bist", "salida_bench"], filas)


def lean() -> None:
    print("[6/7] Verificación formal en Lean 4")
    d = RAIZ / "lean"
    env = {**os.environ, "PATH": str(Path.home() / ".elan" / "bin") + os.pathsep + os.environ.get("PATH", "")}
    if shutil.which("lake", path=env["PATH"]) is None:
        raise Error("lake no está instalado (véase REPRODUCIR.md) o use --sin-lean")

    def crono(*cmd: str) -> tuple[float, subprocess.CompletedProcess[str]]:
        t = time.monotonic()
        p = corre([shutil.which(cmd[0], path=env["PATH"]) or cmd[0], *cmd[1:]], cwd=d, env=env)
        return round(time.monotonic() - t, 3), p

    crono("lake", "clean")
    tb, _ = crono("lake", "build")
    tc, _ = crono("lake", "env", "leanchecker", *MODULOS, "VidaWave")
    ta, pa = crono("lake", "env", "lean", "AxiomAudit.lean")
    ver = crono("lean", "--version")[1].stdout.strip()
    ax = C.parse_lean_axioms_output(pa.stdout)
    viejo = C.parse_lean_axioms_output((d / "AXIOMAS_VERIFICADOS.txt").read_text(encoding="utf-8"))
    if ax != viejo:
        raise Error("los axiomas recalculados difieren de lean/AXIOMAS_VERIFICADOS.txt")
    m = re.search(r"AXIOM_AUDIT_PASS: (\d+) theorems and (\d+) defs", pa.stdout)
    if not m:
        raise Error("AxiomAudit.lean no emitió AXIOM_AUDIT_PASS")
    filas: list[list[object]] = []
    tot = [0] * 5
    for mod in MODULOS:
        src = (d / f"{mod}.lean").read_text(encoding="utf-8")
        limpio = C.strip_lean_comments_and_strings(src)
        t, _ = crono("lake", "env", "lean", f"{mod}.lean")
        cuenta = {k: len(re.findall(rf"(?<![\w'.]){k}(?![\w'])", limpio)) for k in ("sorry", "admit", "bv_decide")}
        nt = len(re.findall(r"(?m)^\s*(?:@\[[^\]]*\]\s*)*(?:private |protected )?(?:theorem|lemma)\s", limpio))
        nl = len(src.splitlines())
        ns = {"CaracterizacionF": "CaracterizacionF", "LiftingExacto": "Lifting", "ZigZag": "ZigZag"}[mod]
        usados = sorted(set().union(*(v for k, v in ax.items() if k.startswith(f"VidaWave.{ns}."))))
        filas.append([mod, nl, nt, t, *cuenta.values(), ";".join(usados), 0])
        tot[0] += nl
        tot[1] += nt
        for i, k in enumerate(cuenta.values()):
            tot[2 + i] += k
    filas += [["TOTAL_3_modulos", tot[0], tot[1], "NA", *tot[2:], "Classical.choice;Quot.sound;propext", 0],
              ["lake_build_limpio", "NA", "NA", tb, "NA", "NA", "NA", "NA", 0],
              ["leanchecker", "NA", "NA", tc, "NA", "NA", "NA", "NA", 0],
              ["AxiomAudit", "NA", m.group(1), ta, "NA", "NA", "NA", "Classical.choice;Quot.sound;propext", 0]]
    escribe("lean_verificacion.csv", ["elemento", "lineas", "teoremas", "segundos", "sorry", "admit", "bv_decide",
                                      "axiomas", "codigo_salida"], filas)
    (INFORMES / "LEAN-AXIOMAS.txt").write_text(
        "VIDA-Wave v1.0.0 - salida literal de `lake env lean AxiomAudit.lean`\n"
        f"Generado por scripts/build_and_verify.py en el equipo de evidencia/datos/entorno.csv\n{ver}\n\n"
        + pa.stdout.rstrip() + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cc", default=os.environ.get("CC") or next(
        (c for c in ("gcc", "clang", "x86_64-w64-mingw32-clang") if shutil.which(c)), "gcc"))
    ap.add_argument("--sin-lean", action="store_true", help="omite Lean (conserva lean_verificacion.csv previo)")
    ap.add_argument("--sin-compat", action="store_true", help="omite los demás compiladores")
    ap.add_argument("--sin-avx2", action="store_true", help="omite la ruta AVX2 aunque el procesador la tenga")
    a = ap.parse_args()
    DATOS.mkdir(parents=True, exist_ok=True)
    try:
        sello()
        cad = Cadena(a.cc)
        cad.avx2 = not a.sin_avx2 and cad.procesador_con_avx2()
        if not cad.avx2:
            print("      Sin AVX2: se miden solo las rutas escalar y SWAR.")
        entorno(cad)
        experimentos(cad)
        ejemplo_papel_y_lapiz.main()
        if not a.sin_compat:
            compatibilidad(cad)
        if not a.sin_lean:
            lean()
    except (Error, OSError, subprocess.SubprocessError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print("[7/7] Evaluación literal del prerregistro")
    rc = EV.main()
    res = C.extract_prereg_verdicts_csv(DATOS / "evaluacion_prerregistro.csv")
    if not cad.avx2:
        print("Este procesador no midió AVX2. El prerregistro exige esa ruta en P2 y P5: por eso salen FALLA aquí.")
    return rc or (0 if all(v == "CUMPLE" for v in res.values()) else 1)


if __name__ == "__main__":
    raise SystemExit(main())
