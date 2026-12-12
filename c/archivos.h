/*
 * archivos.h - guardar la salida con cuidado.
 *
 * Como cuando uno guarda un documento importante:
 *   1. No pisar un archivo que ya existe, salvo que se pida (opcion -f).
 *   2. Escribir primero una copia aparte (junto a la salida, con un nombre
 *      corto como "~hz1234-1.parcial"), mandarla al disco y solo al final
 *      ponerle el nombre bueno. Si algo falla a la mitad (disco lleno, se
 *      corta la luz), el nombre bueno nunca queda con un archivo a medias.
 *      En Windows la copia se borra sola si el programa muere a la mitad.
 *   3. Saber si dos nombres llevan al mismo archivo, para no escribir la
 *      salida encima de la entrada.
 *
 * Windows y Linux/macOS hacen esto con funciones distintas: archivos.c
 * esconde esas diferencias, igual que hilos.c con los hilos.
 */
#ifndef ARCHIVOS_H
#define ARCHIVOS_H

#include <stddef.h>

/* Que hay en una ruta. */
enum {
    RUTA_NO_EXISTE = 0,
    RUTA_ARCHIVO,       /* un archivo normal */
    RUTA_CARPETA,
    RUTA_OTRO,          /* un dispositivo, como NUL en Windows o /dev/null */
    RUTA_DISCO          /* un disco entero (/dev/sda): nunca se escribe ahi */
};
int ruta_tipo(const char *ruta);

/* 1 si las dos rutas llevan al mismo archivo, aunque se escriban distinto
   (mayusculas, ".\", enlaces...). 0 si no, o si no se puede saber. */
int ruta_mismo_archivo(const char *a, const char *b);

/* Como termino el guardado. */
enum {
    GUARDAR_BIEN = 0,
    GUARDAR_YA_EXISTE,  /* la salida ya existia y no se pidio reemplazarla */
    GUARDAR_CARPETA,    /* la salida es una carpeta */
    GUARDAR_FALLO       /* no se pudo escribir: la carpeta no existe, no hay
                           permiso, el disco se lleno... */
};

/* Guarda 'largo' bytes en 'ruta' con las protecciones de arriba. Si algo
   falla, la ruta queda como estaba y no queda ninguna copia aparte.
   - reemplazar = 0: si la ruta ya existe, no la toca.
   - reemplazar = 1: la reemplaza, pero solo cuando la copia nueva ya esta
     completa en el disco. El archivo nuevo toma los permisos y las marcas
     (oculto, sistema) del viejo.
   A un dispositivo (NUL, /dev/null) se le escribe directo: ahi no hay nada
   que pisar ni que dejar a medias. */
int guardar_seguro(const char *ruta, const void *datos, size_t largo, int reemplazar);

/* Despues de un GUARDAR_FALLO: por que fallo, en pocas palabras ("la carpeta
   no existe", "otro programa la tiene abierta"...), o NULL si no se sabe. */
const char *guardar_motivo(void);

#endif
