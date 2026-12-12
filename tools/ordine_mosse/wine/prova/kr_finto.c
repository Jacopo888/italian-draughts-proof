/* kr_finto.c -- DLL FINTA con l'interfaccia CheckerBoard, solo per le prove di kr_ospite.c
 * (test_kingsrow.py, classe OspiteC).  Non e' un motore: rimanda indietro i parametri ricevuti,
 * cosi' la prova controlla che l'ospite li passi e li legga senza errori.  Importa egdb_finto()
 * da egdb64.dll (finta anch'essa), come il motore vero importa egdb64.dll dalla cartella superiore.
 *
 *   x86_64-w64-mingw32-gcc -shared -O2 -o egdb64.dll egdb_finto.c
 *   x86_64-w64-mingw32-gcc -shared -O2 -o kr_italian64.dll kr_finto.c egdb64.dll
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    int x, y;
} coor;

typedef struct {
    int jumps, newpiece, oldpiece;
    coor from, to;
    coor path[12];
    coor del[12];
    int delpiece[12];
} CBmove;

__declspec(dllimport) int egdb_finto(void);

__declspec(dllexport) int getmove(int b[8][8], int color, double maxtime, char str[1024], int *playnow, int info,
                                  int moreinfo, CBmove *mv) {
    int i, j, somma = 0;
    if (b[0][0] == 99) /* prova del crash */
        *(volatile int *)0 = 1;
    if (b[0][0] == 98) /* prova del blocco */
        Sleep(INFINITE);
    for (i = 0; i < 8; i++)
        for (j = 0; j < 8; j++)
            somma += b[i][j] * (8 * i + j + 1);
    b[7][7] += 1;
    mv->jumps = 2;
    mv->newpiece = color;
    mv->oldpiece = 5;
    mv->from.x = 1;
    mv->from.y = 2;
    mv->to.x = 3;
    mv->to.y = 4;
    mv->path[11].x = 6;
    mv->del[1].y = 5;
    mv->delpiece[11] = 9;
    snprintf(str, 1024, "value=%d, maxtime=%.3f, color=%d, info=%d, moreinfo=%d, playnow=%d, egdb=%d", somma, maxtime,
             color, info, moreinfo, *playnow, egdb_finto());
    return 3;
}

__declspec(dllexport) int enginecommand(char str[256], char reply[1024]) {
    if (!strcmp(str, "get gametype")) {
        strcpy(reply, "22");
        return 1;
    }
    if (!strcmp(str, "cwd")) {
        GetCurrentDirectoryA(1024, reply);
        return 1;
    }
    if (!strcmp(str, "strano")) {
        strcpy(reply, "a\"b\\c\nd\te\xe8" "f");
        return 1;
    }
    if (!strcmp(str, "crash"))
        *(volatile int *)0 = 1;
    if (!strncmp(str, "eco ", 4)) {
        snprintf(reply, 1024, "%s", str + 4);
        return (int)strlen(str);
    }
    strcpy(reply, "?");
    return 0;
}
