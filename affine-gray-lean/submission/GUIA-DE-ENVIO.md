# Guía de envío (para Miguel)

Estado al 26 de diciembre de 2026. Todo lo que dice «comprobado» se leyó ese día en la web de
cada revista; lo que no se pudo leer está marcado.

## Qué hay para enviar

- `../paper/paper.pdf`: el artículo (12 páginas, en inglés).
- `../lean/`, `../scripts/`: material suplementario (pruebas en Lean 4 y comprobaciones).
- `email-to-editors.md`: consulta previa al editor, lista para copiar.
- `cover-letter.md`: carta de presentación para el envío formal.

## El resultado, en una frase

Para `a` impar, la función `F(h) = ((a·h + c) mod 2^k) XOR (h >> 1)` es una permutación de las
palabras de `k` bits **si y solo si** `a ≡ 2c + 1 (mod 2^k)`. En tus Volúmenes 01 y 20 estaba
la suficiencia y la necesidad «para todos los anchos a la vez»; lo nuevo es que basta **un
solo ancho**, más el primer ancho donde falla y el caso `a = 2^s`.

## Antes de enviar: lo que solo tú puedes hacer

1. **Leer y poder defender cada demostración.** Sobre todo el Lema 15 (Flip) y el Teorema 16.
   Un árbitro puede escribirte con preguntas y tienes que poder contestarlas tú.
2. **Declaración de uso de IA** (Sección 9 del artículo, página 10). Ya no tiene recuadro
   pendiente. Dice lo que es tuyo: el programa de investigación, la familia, el criterio, la
   pregunta y el método (caja negra, controles ciegos y negativos), y que tú dirigiste las
   sesiones. También dice, porque es lo que ocurrió, que el teorema principal nuevo, su
   demostración, los archivos Lean nuevos y el primer borrador del texto los produjo Claude
   bajo tu dirección, y que las compilaciones y los scripts se ejecutaron en esas sesiones.
   No afirma nada sobre lo que ejecutaste o cambiaste tú en tu equipo (lo omitimos a petición
   tuya, 26 dic 2026). Queda una sola frase por actualizar: la última, que dice que a la fecha
   del borrador sigues leyendo las demostraciones. Cámbiala cuando termines. Si la revista
   pide nombre y versión exacta de las herramientas de IA, eso lo pones tú, y revisa su
   política: varias exigen que la redacción sea del autor.
3. **Afiliación y correo**: confirmados (26 dic 2026). Instituto ODM, Aguascalientes, México;
   el correo ya está en el artículo y en las cartas.
4. **Declaraciones habituales**: financiación (si no hay, «This research received no specific
   funding»), conflicto de intereses (ninguno), y que el texto no está enviado a otra revista.
5. **Licencia**: decidida (26 dic 2026). Esta carpeta lleva las del Volumen 20: CC BY 4.0 para
   el texto y Apache-2.0 para el código, y está archivada aparte con su propio DOI. Queda una
   contradicción en la raíz del repositorio que un árbitro puede encontrar: allí dice «MIT +
   NO CLAUDE» y el README acredita a Claude como «co-creador», mientras que el artículo dice
   que ninguna IA es autora y que Claude redactó partes. Conviene aclararlo en la raíz.
6. **Preprint publicado** (26 dic 2026): https://doi.org/10.5281/zenodo.25644905, versión
   0.1.0, con el PDF y el zip de esta carpeta (sin `submission/`). Es el DOI que cita la
   sección «Availability». Los archivos publicados ya no se cambian: si el artículo cambia,
   se sube una versión nueva en Zenodo (mismo registro, botón «New version»), que recibe su
   propio DOI; el DOI `10.5281/zenodo.25644904` apunta siempre a la última.
7. (Opcional) Mirar en una biblioteca el volumen 4A impreso de Knuth, sección 7.2.1.1: la cita
   se comprobó en el borrador público de 2004 y el número del ejercicio puede haber cambiado.

## Dónde enviarlo: recomendación sincera

El problema principal no es la matemática sino las reglas sobre IA. Varias revistas donde el
tema encajaría no aceptan textos redactados por IA, y este borrador lo está.

| Revista | Coste | Encaje | Regla sobre IA (comprobado) | Veredicto |
|---|---|---|---|---|
| **The Art of Discrete and Applied Mathematics (ADAM)** | Gratis | Bueno: admite notas cortas y programas adjuntos | No se encontró política propia; sigue el código de la EMS (no leído) | **Primera opción, consultando antes al editor** |
| Discrete Mathematics Letters | Gratis | Bueno, pero máximo 8 páginas en su plantilla | No se encontró política | Segunda opción; habría que recortar la sección de Lean |
| Revistas de Elsevier (p. ej. Discrete Applied Mathematics) | Gratis sin acceso abierto | Razonable | Permiten IA como apoyo si se declara y el autor revisa y edita | Tercera opción; son más exigentes con la novedad |
| Integers | Gratis | Muy bueno por tema | «La redacción debe ser del autor, no generada por IA» | Solo si reescribes tú todo el texto |
| Annals of Formalized Mathematics | Gratis | Por la parte de Lean | «Solo manuscritos de autoría humana» | Igual: solo reescrito por ti; y prefieren desarrollos grandes |
| Journal of Formalized Reasoning | Gratis | — | — | Parece inactiva: último número de diciembre de 2020 |
| NNTDM, Journal of Integer Sequences | — | — | — | Cerradas a envíos nuevos hasta 2027 |

No se pudieron leer (la web no respondió): las guías de Information Processing Letters y de
Journal of Automated Reasoning.

**Expectativa realista.** Es una nota corta y elemental de un autor sin trayectoria, con uso
intenso de IA declarado. Lo honesto es contar con que puede haber uno o dos rechazos. Lo que
juega a favor: el enunciado es limpio, la prueba está verificada por máquina y todo es
reproducible en segundos. Ocultar el uso de IA no es una opción: sería una falta grave y
además es fácil de detectar.

## Pasos

1. Haz los puntos 1 a 4 de arriba (el 5 y el 6 ya están hechos).
2. **Consulta enviada a ADAM** el 26 dic 2026 (02:18 UTC) desde tu Gmail, con tu
   autorización, al «Principal Contact» de la revista (la editora gerente; su dirección está
   en https://adam-journal.eu/index.php/ADAM/about/contact). El texto es el de
   `email-to-editors.md`. Pregunta solo una cosa: si considerarían un manuscrito con este uso
   de IA declarado. No la reenvíes; la respuesta llegará a ese mismo hilo de tu correo. Un
   detalle: el servicio de envío convirtió el enlace del DOI en un enlace de redirección de
   Google, que lleva al DOI correcto con un clic de más. En próximos correos conviene
   escribir el DOI sin «https://».
3. Si responden que sí: regístrate en su sistema (OJS), sube el PDF y pega la carta de
   `cover-letter.md`. Si responden que no: misma consulta a Discrete Mathematics Letters.
4. El preprint ya está en Zenodo (punto 6 de arriba); díselo al editor, que es lo habitual.
   En arXiv haría falta que alguien te avale (endorsement) y suelen rechazar trabajos muy
   cortos.
5. Si un árbitro pide cambios, se pueden preparar aquí mismo.

## Alternativa si quieres optar a Integers o AFM

Reescribir el artículo con tus propias palabras, usando este borrador como guion: las
demostraciones son cortas y el contenido matemático no cambia. Es más trabajo, pero abre las
dos revistas donde el tema encaja mejor.
