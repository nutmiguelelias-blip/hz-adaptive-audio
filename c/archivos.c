/*
 * archivos.c - guardar la salida con cuidado (ver archivos.h).
 *
 * La idea, en tres pasos:
 *   1) Se escribe una copia aparte, junto a la salida, con un nombre corto
 *      que todavia no existe ("~hz1234-1.parcial": 1234 es el numero del
 *      proceso). Corto a proposito: asi la copia nunca pasa el limite de
 *      largo de nombre aunque la salida tenga un nombre muy largo.
 *   2) Se manda al disco (para que un corte de luz no la deje a medias).
 *   3) Se le pone el nombre bueno. Ese cambio de nombre es "todo o nada":
 *      quien abra el nombre bueno ve el archivo viejo completo o el nuevo
 *      completo, nunca una mezcla.
 *
 * En Windows, ademas, la copia nace marcada "borrar al cerrar": si el
 * programa muere a la mitad (Ctrl+C, cerrar la ventana, el Administrador de
 * tareas), Windows la borra solo. Es como escribir en una hoja que se
 * autodestruye salvo que uno la firme al final. En Linux y macOS no existe
 * esa marca: ahi la copia se borra si llega Ctrl+C o una orden de terminar
 * (no si el programa muere de golpe, por ejemplo con "kill -9").
 */
#if defined(_WIN32)
#  if !defined(_WIN32_WINNT) || _WIN32_WINNT < 0x0602
#    undef _WIN32_WINNT
#    define _WIN32_WINNT 0x0602      /* Windows 8 o mas nuevo: FileIdInfo */
#  endif
#elif defined(__linux__)
#  define _GNU_SOURCE                   /* Linux: syscall() para renameat2 */
#elif defined(__APPLE__)
#  define _DARWIN_C_SOURCE              /* macOS: F_FULLFSYNC y renamex_np */
#elif !defined(_POSIX_C_SOURCE)
#  define _POSIX_C_SOURCE 200809L
#endif

#include <errno.h>
#include <fcntl.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

#include "archivos.h"

/* Por que fallo el ultimo guardado, en palabras (o NULL si no se sabe). */
static const char *motivo_guardar = NULL;
const char *guardar_motivo(void) { return motivo_guardar; }

/* Arma el nombre de la copia: la carpeta de 'ruta' + "~hz<proceso>-<k>.parcial".
   'separadores' son los caracteres que separan carpetas en este sistema. */
static void nombre_copia(char *copia, size_t tam, const char *ruta, unsigned long proceso,
                         int k, const char *separadores)
{
    size_t carpeta = 0;                         /* cuantas letras son la carpeta */
    for (size_t i = 0; ruta[i]; i++)
        if (strchr(separadores, ruta[i]))
            carpeta = i + 1;
#ifdef _WIN32
    if (carpeta == 0 && ruta[0] && ruta[1] == ':')
        carpeta = 2;                            /* "C:x.wav": la carpeta actual de C: */
#endif
    snprintf(copia, tam, "%.*s~hz%lu-%d.parcial", (int)carpeta, ruta, proceso, k);
}

#ifdef _WIN32
/* ------------------------------------------------------------------------- */
/* Windows                                                                    */
/* ------------------------------------------------------------------------- */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <aclapi.h>

int ruta_tipo(const char *ruta)
{
    struct _stat64 st;
    /* "D:" a secas quiere decir "la carpeta actual de D:", pero _stat64 no
       la reconoce; "D:." si. */
    char unidad[4] = {ruta[0], ':', '.', '\0'};
    if (ruta[0] && ruta[1] == ':' && ruta[2] == '\0')
        ruta = unidad;
    if (_stat64(ruta, &st) != 0)
        return RUTA_NO_EXISTE;
    switch (st.st_mode & _S_IFMT) {
    case _S_IFREG: return RUTA_ARCHIVO;
    case _S_IFDIR: return RUTA_CARPETA;
    default:       return RUTA_OTRO;       /* NUL y otros dispositivos */
    }
}

/* El "numero de identidad" de un archivo: volumen + numero de archivo.
   Primero se pide el numero largo (128 bits), que es unico tambien en ReFS;
   si el sistema no lo da, el corto (64 bits). Devuelve 0 si no se sabe. */
typedef struct {
    unsigned long long volumen;
    unsigned char id[16];
} Identidad;

static int identidad(const char *ruta, Identidad *idn)
{
    HANDLE h = CreateFileA(ruta, 0, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           NULL, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, NULL);
    if (h == INVALID_HANDLE_VALUE)
        return 0;
    memset(idn, 0, sizeof *idn);
    FILE_ID_INFO largo;
    BY_HANDLE_FILE_INFORMATION corto;
    int ok = 0;
    if (GetFileInformationByHandleEx(h, FileIdInfo, &largo, sizeof largo)) {
        idn->volumen = largo.VolumeSerialNumber;
        memcpy(idn->id, &largo.FileId, sizeof idn->id);
        ok = 1;
    } else if (GetFileInformationByHandle(h, &corto)) {
        idn->volumen = corto.dwVolumeSerialNumber;
        memcpy(idn->id, &corto.nFileIndexLow, 4);
        memcpy(idn->id + 4, &corto.nFileIndexHigh, 4);
        ok = 1;
    }
    CloseHandle(h);
    /* Algunas unidades de red o virtuales dan numero 0 a todos sus archivos:
       eso no identifica nada, asi que se responde "no se sabe". */
    static const unsigned char cero[16] = {0};
    if (ok && !memcmp(idn->id, cero, sizeof cero))
        ok = 0;
    return ok;
}

int ruta_mismo_archivo(const char *a, const char *b)
{
    Identidad ia, ib;
    return identidad(a, &ia) && identidad(b, &ib) &&
           ia.volumen == ib.volumen && !memcmp(ia.id, ib.id, sizeof ia.id);
}

/* En Windows la salida se guarda en el nombre tal como se escribio. */
static char *destino_real(const char *ruta)
{
    (void)ruta;
    return NULL;
}

/* Traduce el ultimo error de Windows a palabras para el mensaje. */
static const char *motivo_windows(DWORD e)
{
    switch (e) {
    case ERROR_DISK_FULL:
    case ERROR_HANDLE_DISK_FULL:
        return "no hay espacio en el disco; con -f hace falta espacio para la version vieja y la nueva a la vez";
    case ERROR_FILENAME_EXCED_RANGE:   return "la ruta es demasiado larga";
    case ERROR_PATH_NOT_FOUND:         return "la carpeta no existe";
    case ERROR_ACCESS_DENIED:          return "no hay permiso, o el archivo es de solo lectura";
    case ERROR_SHARING_VIOLATION:
    case ERROR_LOCK_VIOLATION:         return "otro programa la tiene abierta";
    case ERROR_INVALID_NAME:           return "el nombre no es valido";
    case ERROR_WRITE_PROTECT:          return "el disco esta protegido contra escritura";
    default:                           return NULL;
    }
}

/* La copia aparte mientras se escribe. */
typedef struct {
    HANDLE h;
    char *ruta;
    int pendiente;       /* 1 = la copia todavia no tiene el nombre bueno */
    int marcada;         /* 1 = Windows la borrara solo al cerrarla */
} Copia;

/* Marca (1) o desmarca (0) la copia para que Windows la borre al cerrarla.
   Algunas unidades (virtuales, de terceros) no aceptan la marca: entonces
   cerrar_copia() la borra a mano. */
static void borrar_al_cerrar(Copia *c, int si)
{
    FILE_DISPOSITION_INFO d;
    d.DeleteFile = si ? TRUE : FALSE;
    BOOL ok = SetFileInformationByHandle(c->h, FileDispositionInfo, &d, sizeof d);
    c->marcada = si && ok;
}

/* Crea la copia con un nombre libre. Se abre sin compartirla (ningun otro
   programa la puede abrir ni trabar) y con permiso de borrarla y de cambiar
   sus permisos. Devuelve 1 si la creo. */
static int crear_copia(Copia *c, const char *ruta)
{
    size_t tam = strlen(ruta) + 48;
    c->ruta = malloc(tam);
    if (!c->ruta)
        return 0;
    for (int k = 1; k <= 100; k++) {
        nombre_copia(c->ruta, tam, ruta, (unsigned long)GetCurrentProcessId(), k, "\\/");
        c->h = CreateFileA(c->ruta, GENERIC_WRITE | DELETE | WRITE_DAC | FILE_READ_ATTRIBUTES, 0,
                           NULL, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, NULL);
        if (c->h != INVALID_HANDLE_VALUE) {
            c->pendiente = 1;
            borrar_al_cerrar(c, 1);     /* si el programa muere, la copia se va sola */
            return 1;
        }
        DWORD e = GetLastError();
        /* Si el nombre ya esta ocupado (por un archivo o por una carpeta con
           ese nombre), se prueba el siguiente; cualquier otro error es real. */
        int ocupado = e == ERROR_FILE_EXISTS || e == ERROR_ALREADY_EXISTS ||
                      (e == ERROR_ACCESS_DENIED && GetFileAttributesA(c->ruta) != INVALID_FILE_ATTRIBUTES);
        if (!ocupado) {
            motivo_guardar = motivo_windows(e);
            break;
        }
        if (k == 100)
            motivo_guardar = "no se encontro un nombre libre para la copia aparte";
    }
    free(c->ruta);
    c->ruta = NULL;
    return 0;
}

static int escribir_copia(Copia *c, const void *datos, size_t largo)
{
    const char *p = datos;
    while (largo > 0) {
        DWORD pedazo = largo > (1u << 30) ? (1u << 30) : (DWORD)largo, escrito = 0;
        if (!WriteFile(c->h, p, pedazo, &escrito, NULL) || escrito != pedazo) {
            motivo_guardar = motivo_windows(GetLastError());
            return 0;
        }
        p += pedazo;
        largo -= pedazo;
    }
    return 1;
}

/* Manda la copia al disco. Algunas unidades (de red, virtuales) no saben
   hacerlo: eso no se cuenta como error. */
static int copia_al_disco(Copia *c)
{
    if (FlushFileBuffers(c->h))
        return 1;
    DWORD e = GetLastError();
    if (e == ERROR_INVALID_FUNCTION || e == ERROR_NOT_SUPPORTED)
        return 1;
    motivo_guardar = motivo_windows(e);
    return 0;
}

/* Con -f: la copia toma los permisos y las marcas (oculto, sistema) del
   archivo que va a reemplazar, para que reemplazar no cambie quien puede
   abrirlo. Si no se puede, se sigue: el contenido es lo que importa. */
static void copiar_permisos(Copia *c, const char *viejo)
{
    PACL dacl = NULL;
    PSECURITY_DESCRIPTOR sd = NULL;
    if (GetNamedSecurityInfoA(viejo, SE_FILE_OBJECT, DACL_SECURITY_INFORMATION,
                              NULL, NULL, &dacl, NULL, &sd) == ERROR_SUCCESS) {
        SECURITY_DESCRIPTOR_CONTROL control = 0;
        DWORD version;
        GetSecurityDescriptorControl(sd, &control, &version);
        /* "Protegido" = permisos propios que no se heredan de la carpeta. */
        SECURITY_INFORMATION que = DACL_SECURITY_INFORMATION |
            ((control & SE_DACL_PROTECTED) ? PROTECTED_DACL_SECURITY_INFORMATION
                                           : UNPROTECTED_DACL_SECURITY_INFORMATION);
        SetSecurityInfo(c->h, SE_FILE_OBJECT, que, NULL, NULL, dacl, NULL);
        LocalFree(sd);
    }
    DWORD marcas = GetFileAttributesA(viejo);
    FILE_BASIC_INFO basico;
    if (marcas != INVALID_FILE_ATTRIBUTES &&
        GetFileInformationByHandleEx(c->h, FileBasicInfo, &basico, sizeof basico)) {
        basico.FileAttributes |= marcas & (FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM |
                                           FILE_ATTRIBUTE_NOT_CONTENT_INDEXED);
        SetFileInformationByHandle(c->h, FileBasicInfo, &basico, sizeof basico);
    }
}

/* Le pone a la copia el nombre bueno, usando la misma manija (nadie mas la
   tiene abierta, asi que nadie puede estorbar). */
static int renombrar_copia(Copia *c, const char *ruta, int reemplazar)
{
    /* Windows pide aqui la ruta completa y en letras "anchas" (UTF-16). Se
       convierte con la misma pagina de codigos que usan las funciones "A". */
    int n = MultiByteToWideChar(CP_ACP, 0, ruta, -1, NULL, 0);
    wchar_t *ancha = n > 0 ? malloc((size_t)n * sizeof *ancha) : NULL;
    if (!ancha)
        return GUARDAR_FALLO;
    MultiByteToWideChar(CP_ACP, 0, ruta, -1, ancha, n);
    DWORD m = GetFullPathNameW(ancha, 0, NULL, NULL);
    size_t tam = offsetof(FILE_RENAME_INFO, FileName) + ((size_t)m + 1) * sizeof(WCHAR);
    FILE_RENAME_INFO *info = m ? calloc(1, tam) : NULL;
    if (!info) {
        free(ancha);
        return GUARDAR_FALLO;
    }
    DWORD largo = GetFullPathNameW(ancha, m, info->FileName, NULL);
    free(ancha);
    info->ReplaceIfExists = reemplazar ? TRUE : FALSE;
    info->RootDirectory = NULL;
    info->FileNameLength = largo * (DWORD)sizeof(WCHAR);

    borrar_al_cerrar(c, 0);          /* ya esta completa: ahora si se queda */
    BOOL ok = SetFileInformationByHandle(c->h, FileRenameInfo, info, (DWORD)tam);
    DWORD e = GetLastError();
    free(info);
    if (ok) {
        c->pendiente = 0;
        FlushFileBuffers(c->h);      /* que el cambio de nombre tambien llegue al disco */
        return GUARDAR_BIEN;
    }
    borrar_al_cerrar(c, 1);          /* fallo: la copia se borra al cerrar */
    /* "Ya existe" solo tiene sentido si no se pidio reemplazar. */
    if (!reemplazar && (e == ERROR_ALREADY_EXISTS || e == ERROR_FILE_EXISTS))
        return GUARDAR_YA_EXISTE;
    motivo_guardar = motivo_windows(e);
    if (reemplazar && e == ERROR_ACCESS_DENIED) {
        /* Al reemplazar, Windows responde "sin permiso" tanto si el viejo es
           de solo lectura como si otro programa lo tiene abierto (un
           reproductor, por ejemplo). Se averigua cual de los dos es. */
        DWORD marcas = GetFileAttributesA(ruta);
        if (marcas != INVALID_FILE_ATTRIBUTES && (marcas & FILE_ATTRIBUTE_READONLY)) {
            motivo_guardar = "el archivo que se iba a reemplazar es de solo lectura";
        } else {
            HANDLE prueba = CreateFileA(ruta, GENERIC_READ, 0, NULL, OPEN_EXISTING, 0, NULL);
            if (prueba != INVALID_HANDLE_VALUE)
                CloseHandle(prueba);
            else if (GetLastError() == ERROR_SHARING_VIOLATION)
                motivo_guardar = "otro programa tiene abierto el archivo que se iba a reemplazar; "
                                 "cierralo y vuelve a intentar";
        }
    }
    return GUARDAR_FALLO;
}

/* Cierra la copia. Si quedo marcada "borrar al cerrar", desaparece aqui. */
static void cerrar_copia(Copia *c)
{
    CloseHandle(c->h);
    if (c->pendiente && !c->marcada)
        DeleteFileA(c->ruta);        /* la unidad no acepto la marca: a mano */
    free(c->ruta);
}

#else
/* ------------------------------------------------------------------------- */
/* Linux, macOS y otros sistemas POSIX                                        */
/* (compilado con zig cc para Linux y macOS; todavia sin correr ahi)          */
/* ------------------------------------------------------------------------- */
#include <signal.h>
#include <unistd.h>
#if defined(__linux__)
#  include <sys/syscall.h>
#endif

/* Nombres que en realidad son "la salida de la consola" o un archivo ya
   abierto: /dev/stdout, /dev/fd/1, /proc/self/fd/1... Aunque digan ser un
   archivo normal (por ejemplo cuando la salida se manda a un archivo con
   ">"), hay que escribirles directo: no se les puede poner una copia aparte
   al lado. OJO: no todo /dev es especial; /dev/shm guarda archivos normales
   (en memoria) y ahi si se protegen como en cualquier carpeta. */
static int es_especial(const char *ruta)
{
    if (!strcmp(ruta, "/dev/stdout") || !strcmp(ruta, "/dev/stderr") ||
        !strncmp(ruta, "/dev/fd/", 8))
        return 1;
    if (strncmp(ruta, "/proc/", 6) != 0)
        return 0;
    const char *resto = strchr(ruta + 6, '/');     /* /proc/<algo>/fd/<n> */
    return resto && !strncmp(resto, "/fd/", 4);
}

int ruta_tipo(const char *ruta)
{
    struct stat st;
    if (stat(ruta, &st) != 0)
        return RUTA_NO_EXISTE;
    if (S_ISBLK(st.st_mode))
        return RUTA_DISCO;          /* un disco entero, como /dev/sda: nunca */
    if (S_ISDIR(st.st_mode))
        return RUTA_CARPETA;
    if (!S_ISREG(st.st_mode))
        return RUTA_OTRO;           /* /dev/null, una tuberia, una terminal */
    if (es_especial(ruta))
        return RUTA_OTRO;
    char *real = realpath(ruta, NULL);
    int especial = real && es_especial(real);
    free(real);
    return especial ? RUTA_OTRO : RUTA_ARCHIVO;
}

int ruta_mismo_archivo(const char *a, const char *b)
{
    struct stat sa, sb;
    return stat(a, &sa) == 0 && stat(b, &sb) == 0 &&
           sa.st_dev == sb.st_dev && sa.st_ino == sb.st_ino;
}

/* Si la salida es un enlace simbolico ("acceso directo") a un archivo, se
   guarda en el archivo al que apunta: el enlace sigue igual y sigue
   apuntando al archivo, ahora con el contenido nuevo. Devuelve la ruta real
   (hay que liberarla) o NULL si no hace falta cambiar nada. */
static char *destino_real(const char *ruta)
{
    struct stat st;
    if (lstat(ruta, &st) != 0 || !S_ISLNK(st.st_mode))
        return NULL;
    return realpath(ruta, NULL);    /* NULL si el enlace no lleva a nada */
}

/* Traduce el ultimo error (errno) a palabras para el mensaje. */
static const char *motivo_posix(int e)
{
    switch (e) {
    case ENOSPC:
#ifdef EDQUOT
    case EDQUOT:
#endif
        return "no hay espacio en el disco; con -f hace falta espacio para la version vieja y la nueva a la vez";
    case ENAMETOOLONG: return "la ruta es demasiado larga";
    case ENOENT:       return "la carpeta no existe";
    case ENOTDIR:      return "una parte de la ruta no es una carpeta";
    case EACCES:
    case EPERM:        return "no hay permiso, o el archivo es de solo lectura";
    case EROFS:        return "el disco es de solo lectura";
    case ETXTBSY:      return "otro programa lo esta usando";
    case EIO:          return "error del disco al escribir";
    default:           return NULL;
    }
}

/* La copia aparte mientras se escribe. */
typedef struct {
    int fd;
    char *ruta;
    int borrar;          /* 1 = al cerrar, borrar la copia */
    int enlazada;        /* 1 = la salida ya es un segundo nombre de la copia */
} Copia;

/* ---- Borrar la copia si llega Ctrl+C ----
   Mientras la copia existe, su nombre queda anotado aqui. Si llega Ctrl+C
   (SIGINT), una orden de terminar (SIGTERM) o se cierra la terminal
   (SIGHUP), se borra la copia y luego el programa termina como siempre.
   unlink() es de las pocas funciones que se pueden usar en ese momento. */
static char *volatile copia_viva = NULL;

static void al_recibir_senal(int senal)
{
    char *r = copia_viva;
    if (r)
        unlink(r);
    signal(senal, SIG_DFL);          /* terminar como si no hubiera nada */
    raise(senal);
}

/* Pone (si = 1) o quita (si = 0) el vigilante. Si una senal estaba
   ignorada (por ejemplo SIGHUP con "nohup"), se deja ignorada; al quitarlo
   se devuelve lo que habia antes. */
static void vigilar_senales(int si)
{
    static const int senales[] = {SIGINT, SIGTERM, SIGHUP};
    static struct sigaction antes[3];
    static int puesto[3];
    for (int i = 0; i < 3; i++) {
        if (si) {
            struct sigaction sa;
            memset(&sa, 0, sizeof sa);
            sa.sa_handler = al_recibir_senal;
            sigemptyset(&sa.sa_mask);
            puesto[i] = 0;
            if (sigaction(senales[i], NULL, &antes[i]) == 0 && antes[i].sa_handler != SIG_IGN)
                puesto[i] = sigaction(senales[i], &sa, NULL) == 0;
        } else if (puesto[i]) {
            sigaction(senales[i], &antes[i], NULL);
            puesto[i] = 0;
        }
    }
}

static int crear_copia(Copia *c, const char *ruta)
{
    size_t tam = strlen(ruta) + 48;
    c->ruta = malloc(tam);
    if (!c->ruta)
        return 0;
    for (int k = 1; k <= 100; k++) {
        nombre_copia(c->ruta, tam, ruta, (unsigned long)getpid(), k, "/");
        c->fd = open(c->ruta, O_WRONLY | O_CREAT | O_EXCL, 0666);
        if (c->fd >= 0) {
            c->borrar = 1;
            c->enlazada = 0;
            copia_viva = c->ruta;
            vigilar_senales(1);
            return 1;
        }
        if (errno != EEXIST) {
            motivo_guardar = motivo_posix(errno);
            break;
        }
        if (k == 100)
            motivo_guardar = "no se encontro un nombre libre para la copia aparte";
    }
    free(c->ruta);
    c->ruta = NULL;
    return 0;
}

static int escribir_copia(Copia *c, const void *datos, size_t largo)
{
    const char *p = datos;
    while (largo > 0) {
        ssize_t n = write(c->fd, p, largo);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0) {
            motivo_guardar = n < 0 ? motivo_posix(errno) : NULL;
            return 0;
        }
        p += n;
        largo -= (size_t)n;
    }
    return 1;
}

/* fsync() que no cuenta como error en sistemas de archivos que no lo usan. */
static int al_disco(int fd)
{
#ifdef F_FULLFSYNC
    /* macOS: fsync() no espera a que el disco termine de verdad; esto si. */
    if (fcntl(fd, F_FULLFSYNC) == 0)
        return 1;
#endif
    if (fsync(fd) == 0)
        return 1;
    return errno == EINVAL
#ifdef ENOTSUP
           || errno == ENOTSUP
#endif
           || errno == ENOSYS;
}

static int copia_al_disco(Copia *c)
{
    if (al_disco(c->fd))
        return 1;
    motivo_guardar = motivo_posix(errno);
    return 0;
}

/* Con -f, el archivo nuevo toma el dueno, el grupo y los permisos del viejo
   (por ejemplo, si el viejo solo lo podia leer su dueno, el nuevo tambien).
   Si no se puede (no se es el dueno), se queda con los de siempre. */
static void copiar_permisos(Copia *c, const char *viejo)
{
    struct stat st;
    if (stat(viejo, &st) != 0)
        return;
    if (fchown(c->fd, st.st_uid, st.st_gid) != 0)
        (void)!fchown(c->fd, (uid_t)-1, st.st_gid);   /* al menos el grupo */
    (void)fchmod(c->fd, st.st_mode & 07777);
}

/* Manda al disco tambien la carpeta: el cambio de nombre se guarda en ella. */
static void carpeta_al_disco(const char *copia)
{
    size_t largo = 0;
    for (size_t i = 0; copia[i]; i++)
        if (copia[i] == '/')
            largo = i + 1;
    char *carpeta = malloc(largo + 2);
    if (!carpeta)
        return;
    if (largo)
        memcpy(carpeta, copia, largo), carpeta[largo] = '\0';
    else
        strcpy(carpeta, ".");
    int fd = open(carpeta, O_RDONLY);
    if (fd >= 0) {
        (void)al_disco(fd);
        close(fd);
    }
    free(carpeta);
}

/* Ponerle el nombre bueno a la copia SOLO si ese nombre no existe, en un
   solo paso (asi nadie puede "colarse" entre revisar y renombrar).
   Devuelve 1 si lo hizo, 0 si el nombre ya existe (errno = EEXIST) y -1 si
   este sistema o este disco no lo permiten. */
static int renombrar_sin_pisar(const char *de, const char *a)
{
#if defined(__linux__) && defined(SYS_renameat2)
    if (syscall(SYS_renameat2, AT_FDCWD, de, AT_FDCWD, a, 1 /* RENAME_NOREPLACE */) == 0)
        return 1;
    if (errno == EEXIST)
        return 0;
    if (errno == EINVAL || errno == ENOSYS || errno == ENOTSUP)
        return -1;                   /* Linux viejo o disco que no lo permite */
    return -2;                       /* otro error: no se pudo */
#elif defined(__APPLE__) && defined(RENAME_EXCL)
    if (renamex_np(de, a, RENAME_EXCL) == 0)
        return 1;
    if (errno == EEXIST)
        return 0;
    if (errno == EINVAL || errno == ENOTSUP)
        return -1;
    return -2;
#else
    (void)de;
    (void)a;
    return -1;
#endif
}

static int renombrar_copia(Copia *c, const char *ruta, int reemplazar)
{
    if (reemplazar) {
        if (rename(c->ruta, ruta) != 0) {
            motivo_guardar = motivo_posix(errno);
            return GUARDAR_FALLO;
        }
        c->borrar = 0;
        carpeta_al_disco(c->ruta);
        return GUARDAR_BIEN;
    }
    /* Sin -f, en orden de preferencia: */
    int r = renombrar_sin_pisar(c->ruta, ruta);       /* 1) en un solo paso */
    if (r == 1) {
        c->borrar = 0;
        carpeta_al_disco(c->ruta);
        return GUARDAR_BIEN;
    }
    if (r == 0)
        return GUARDAR_YA_EXISTE;
    if (r == -2) {
        motivo_guardar = motivo_posix(errno);
        return GUARDAR_FALLO;
    }
    if (link(c->ruta, ruta) == 0) {                   /* 2) un segundo nombre */
        c->enlazada = 1;                              /* la copia se borra al cerrar */
        return GUARDAR_BIEN;
    }
    if (errno == EEXIST)
        return GUARDAR_YA_EXISTE;
    /* 3) Discos sin enlaces (FAT, exFAT, algunas memorias USB): revisar y
       renombrar. Aqui si hay un instante en que otro programa podria crear
       el mismo nombre; es el ultimo recurso. */
    struct stat st;
    if (lstat(ruta, &st) == 0)
        return GUARDAR_YA_EXISTE;
    if (rename(c->ruta, ruta) != 0) {
        motivo_guardar = motivo_posix(errno);
        return GUARDAR_FALLO;
    }
    c->borrar = 0;
    carpeta_al_disco(c->ruta);
    return GUARDAR_BIEN;
}

static void cerrar_copia(Copia *c)
{
    close(c->fd);
    if (c->borrar && unlink(c->ruta) == 0 && c->enlazada)
        carpeta_al_disco(c->ruta);   /* que quede guardado: salida si, copia no */
    copia_viva = NULL;               /* ya no hay copia que vigilar */
    vigilar_senales(0);
    free(c->ruta);
}
#endif

/* ------------------------------------------------------------------------- */
/* Comun a todos los sistemas                                                 */
/* ------------------------------------------------------------------------- */

static int escribir_todo(FILE *f, const void *datos, size_t largo)
{
    return (largo == 0 || fwrite(datos, 1, largo, f) == largo) && fflush(f) == 0;
}

int guardar_seguro(const char *ruta, const void *datos, size_t largo, int reemplazar)
{
    motivo_guardar = NULL;
    int tipo = ruta_tipo(ruta);
    if (tipo == RUTA_CARPETA)
        return GUARDAR_CARPETA;
    if (tipo == RUTA_DISCO) {
        motivo_guardar = "es un disco entero";
        return GUARDAR_FALLO;
    }
    if (tipo == RUTA_OTRO) {
        /* Un dispositivo (NUL, /dev/null): se escribe directo. */
        FILE *f = fopen(ruta, "wb");
        if (!f)
            return GUARDAR_FALLO;
        int ok = escribir_todo(f, datos, largo);
        ok &= fclose(f) == 0;
        return ok ? GUARDAR_BIEN : GUARDAR_FALLO;
    }
    if (tipo == RUTA_ARCHIVO && !reemplazar)
        return GUARDAR_YA_EXISTE;

    /* Si la salida es un enlace simbolico, se guarda en el archivo real. */
    char *real = destino_real(ruta);
    const char *destino = real ? real : ruta;
    Copia c;
    int r = GUARDAR_FALLO;
    if (crear_copia(&c, destino)) {
        /* Con -f, los permisos del viejo se ponen ANTES de escribir: asi,
           mientras se escribe, nadie que no pudiera abrir el viejo puede
           leer la copia. */
        if (tipo == RUTA_ARCHIVO)
            copiar_permisos(&c, destino);
        if (escribir_copia(&c, datos, largo) && copia_al_disco(&c))
            r = renombrar_copia(&c, destino, reemplazar);
        cerrar_copia(&c);
    }
    free(real);
    return r;
}
