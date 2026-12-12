"""Codificador aritmetico (de rango) binario y adaptativo, y el modelo de los residuos.

Idea general (en palabras sencillas):
- Cada decision de si/no (un "bit") se guarda gastando menos de un bit cuando
  ya sabemos que es muy probable. La probabilidad de cada decision se va
  aprendiendo sobre la marcha (adaptativa), igual en el codificador y en el
  decodificador, asi que no hace falta guardar ninguna tabla.
- El esquema del rango de 32 bits con "acarreo pendiente" (cache) es el de
  LZMA (Igor Pavlov, dominio publico). Aqui esta reescrito en Python, con
  probabilidades de 16 bits y velocidad de aprendizaje que empieza rapida y
  luego se calma (contador por contexto, idea comun en compresores de mezcla
  de contextos como PAQ de Matt Mahoney).
- No se usa ninguna biblioteca de compresion: solo enteros de Python.
"""

TOPE = 1 << 24          # si el rango baja de aqui, se saca un byte
LIMITE = 60             # a partir de aqui la velocidad de aprendizaje ya no cambia
# VEL[n] = cuanto se mueve la probabilidad despues de n usos (en 1/65536)
VEL = [int(65536 / (n + 1.5)) for n in range(LIMITE + 1)]


class Codificador:
    """Convierte decisiones de si/no (con su probabilidad) en bytes."""

    def __init__(self):
        self.low = 0             # inicio del intervalo (hasta 33 bits)
        self.rng = 0xFFFFFFFF    # ancho del intervalo (32 bits)
        self.cache = 0           # byte que espera por si llega un acarreo
        self.pend = 1            # cuantos bytes esperan (cache + 0xFF pendientes)
        self.out = bytearray()

    def _desplazar(self):
        # Saca el byte mas alto de 'low', resolviendo el acarreo si lo hay.
        low = self.low
        if low < 0xFF000000 or low > 0xFFFFFFFF:
            acarreo = low >> 32
            t = self.cache
            out = self.out
            while True:
                out.append((t + acarreo) & 0xFF)
                t = 0xFF
                self.pend -= 1
                if self.pend == 0:
                    break
            self.cache = (low >> 24) & 0xFF
        self.pend += 1
        self.low = (low & 0xFFFFFF) << 8

    def bit(self, p, c, i, b):
        """Guarda el bit b usando la probabilidad p[i] (de que salga 0) y la actualiza."""
        q = p[i]
        n = c[i]
        k = VEL[n]
        if n < LIMITE:
            c[i] = n + 1
        corte = (self.rng >> 16) * q
        if b:
            self.low += corte
            self.rng -= corte
            p[i] = q - ((q * k) >> 16)
        else:
            self.rng = corte
            p[i] = q + (((65536 - q) * k) >> 16)
        while self.rng < TOPE:
            self.rng <<= 8
            self._desplazar()

    def directo(self, v, n):
        """Guarda n bits 'crudos' (sin modelo, cada uno vale medio-medio). n <= 16."""
        self.rng >>= n
        self.low += v * self.rng
        while self.rng < TOPE:
            self.rng <<= 8
            self._desplazar()

    def terminar(self):
        for _ in range(5):
            self._desplazar()
        return bytes(self.out)


class Decodificador:
    """Hace exactamente las mismas cuentas que el Codificador, pero al reves."""

    def __init__(self, datos, pos):
        # relleno con ceros por si al final se pide algun byte de mas
        self.d = bytes(datos[pos:]) + b"\x00" * 16
        self.pos = 5
        self.code = int.from_bytes(self.d[0:5], "big")
        self.rng = 0xFFFFFFFF

    def bit(self, p, c, i):
        q = p[i]
        n = c[i]
        k = VEL[n]
        if n < LIMITE:
            c[i] = n + 1
        corte = (self.rng >> 16) * q
        if self.code < corte:
            self.rng = corte
            p[i] = q + (((65536 - q) * k) >> 16)
            b = 0
        else:
            self.code -= corte
            self.rng -= corte
            p[i] = q - ((q * k) >> 16)
            b = 1
        while self.rng < TOPE:
            self.rng <<= 8
            self.code = (self.code << 8) | self.d[self.pos]
            self.pos += 1
        return b

    def directo(self, n):
        self.rng >>= n
        v = self.code // self.rng
        self.code -= v * self.rng
        while self.rng < TOPE:
            self.rng <<= 8
            self.code = (self.code << 8) | self.d[self.pos]
            self.pos += 1
        return v


# ----------------------------------------------------------------------------
# Modelo de los residuos (lo que queda despues de predecir).
#
# Para cada residuo e:
#   u = |e|, b = cuantos bits tiene u (0 si u = 0).
#   1) b se guarda con un arbol binario de 6 decisiones; las probabilidades
#      dependen del "contexto" = tamano reciente de los residuos (promedio movil).
#   2) si u > 0: el signo (contexto: signo del residuo anterior).
#   3) los 2 bits que siguen al bit mas alto de u, con probabilidades propias;
#      los bits de abajo van crudos (casi no se pueden predecir).
# ----------------------------------------------------------------------------

def _contexto(A):
    """Convierte el promedio movil A en un numero de contexto (2 por octava)."""
    q = A.bit_length()
    if q >= 2:
        ctx = (q << 1) | ((A >> (q - 2)) & 1)
    else:
        ctx = q
    return ctx if ctx < 64 else 63


class ModeloResiduos:
    def __init__(self, desp=4, lento=1):
        self.desp = desp              # velocidad del promedio movil: 1/2**desp
        self.lento = lento            # 1 = usar tambien un promedio lento (8 veces mas lento)
        self.pa = [32768] * 12288     # arbol del tamano b (64 x 3 contextos x 64 nodos)
        self.ca = [0] * 12288
        self.pm1 = [32768] * 4096     # primer bit de mantisa (b, contexto)
        self.cm1 = [0] * 4096
        self.pm2 = [32768] * 8192     # segundo bit de mantisa (b, contexto, primer bit)
        self.cm2 = [0] * 8192
        self.ps = [32768] * 3         # signo (segun el signo anterior)
        self.cs = [0] * 3
        self.A = 8 << desp            # promedio movil rapido de |e| (por 2**desp)
        self.S = 8 << (desp + 3)      # promedio movil lento de |e| (por 2**(desp+3))
        self.prev = 0


def codificar_lista(cod, mod, valores):
    """Guarda una lista de residuos enteros con el modelo adaptativo."""
    pa, ca, pm1, cm1, pm2, cm2, ps, cs = (mod.pa, mod.ca, mod.pm1, mod.cm1,
                                          mod.pm2, mod.cm2, mod.ps, mod.cs)
    A = mod.A
    S = mod.S
    prev = mod.prev
    dsp = mod.desp
    dsl = dsp + 3
    lento = mod.lento
    bit = cod.bit
    directo = cod.directo
    for e in valores:
        u = -e if e < 0 else e
        q = A.bit_length()
        ctx = ((q << 1) | ((A >> (q - 2)) & 1)) if q >= 2 else q
        if ctx > 63:
            ctx = 63
        # f: el promedio lento esta por debajo (0), igual (1) o por encima (2) del rapido
        if lento:
            qs = S.bit_length() - 3
            f = 0 if qs < q else (1 if qs == q else 2)
        else:
            f = 0
        base = (ctx * 3 + f) << 6
        b = u.bit_length()
        # 1) tamano b con arbol de 6 decisiones (del bit alto al bajo)
        nodo = 1
        for k in (5, 4, 3, 2, 1, 0):
            t = (b >> k) & 1
            bit(pa, ca, base | nodo, t)
            nodo = (nodo << 1) | t
        if u:
            # 2) signo
            neg = 1 if e < 0 else 0
            bit(ps, cs, prev, neg)
            # 3) mantisa
            if b >= 2:
                m = u - (1 << (b - 1))
                i1 = (b << 6) | ctx
                t1 = (m >> (b - 2)) & 1
                bit(pm1, cm1, i1, t1)
                if b >= 3:
                    t2 = (m >> (b - 3)) & 1
                    bit(pm2, cm2, (i1 << 1) | t1, t2)
                    r = b - 3
                    if r:
                        resto = m & ((1 << r) - 1)
                        while r > 16:
                            r -= 16
                            directo((resto >> r) & 0xFFFF, 16)
                        directo(resto & ((1 << r) - 1), r)
            prev = 2 if neg else 1
        else:
            prev = 0
        A += u - (A >> dsp)
        S += u - (S >> dsl)
    mod.A = A
    mod.S = S
    mod.prev = prev


def decodificar_lista(dec, mod, cuantos):
    """Lee 'cuantos' residuos; repite exactamente las decisiones del codificador."""
    pa, ca, pm1, cm1, pm2, cm2, ps, cs = (mod.pa, mod.ca, mod.pm1, mod.cm1,
                                          mod.pm2, mod.cm2, mod.ps, mod.cs)
    A = mod.A
    S = mod.S
    prev = mod.prev
    dsp = mod.desp
    dsl = dsp + 3
    lento = mod.lento
    bit = dec.bit
    directo = dec.directo
    salida = [0] * cuantos
    for j in range(cuantos):
        q = A.bit_length()
        ctx = ((q << 1) | ((A >> (q - 2)) & 1)) if q >= 2 else q
        if ctx > 63:
            ctx = 63
        # f: el promedio lento esta por debajo (0), igual (1) o por encima (2) del rapido
        if lento:
            qs = S.bit_length() - 3
            f = 0 if qs < q else (1 if qs == q else 2)
        else:
            f = 0
        base = (ctx * 3 + f) << 6
        nodo = 1
        for _ in range(6):
            nodo = (nodo << 1) | bit(pa, ca, base | nodo)
        b = nodo - 64
        if b == 0:
            u = 0
            prev = 0
        else:
            neg = bit(ps, cs, prev)
            if b == 1:
                u = 1
            else:
                i1 = (b << 6) | ctx
                t1 = bit(pm1, cm1, i1)
                if b == 2:
                    m = t1
                else:
                    t2 = bit(pm2, cm2, (i1 << 1) | t1)
                    r = b - 3
                    resto = 0
                    if r:
                        rr = r
                        while rr > 16:
                            rr -= 16
                            resto = (resto << 16) | directo(16)
                        resto = (resto << rr) | directo(rr)
                    m = (((t1 << 1) | t2) << r) | resto
                u = (1 << (b - 1)) + m
            salida[j] = -u if neg else u
            prev = 2 if neg else 1
        A += u - (A >> dsp)
        S += u - (S >> dsl)
    mod.A = A
    mod.S = S
    mod.prev = prev
    return salida
