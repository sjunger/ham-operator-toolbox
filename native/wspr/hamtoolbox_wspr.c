/* HAM Operator Toolbox: Kodierung einer WSPR-Nachricht in 162 Kanalsymbole (0…3) über get_wspr_channel_symbols aus WSJT-X.
 * printdata wird in wsprsim.c definiert (Testausgabe); hier ohne Ausgabe. */
#include <stdlib.h>
#include <string.h>
#include "wsprsim_utils.h"

int printdata = 0;

int hamtoolbox_wspr_symbole(const char *nachricht, unsigned char *symbole)
{
    char text[23];
    char *hashtab = calloc(32768 * 13, 1), *loctab = calloc(32768 * 5, 1);   /* nicht auf den Stapel (Threads) */
    int ok;
    if (!hashtab || !loctab) {
        free(hashtab);
        free(loctab);
        return 0;
    }
    strncpy(text, nachricht, 22);
    text[22] = 0;
    ok = get_wspr_channel_symbols(text, hashtab, loctab, symbole);
    free(hashtab);
    free(loctab);
    return ok;
}
