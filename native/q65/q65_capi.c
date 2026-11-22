/* C-Schnittstelle des Q65-Codecs (aus WSJT-X, GPL-3.0) für HAM Operator Toolbox.
 *
 * q65c_encode: 13 Sechs-Bit-Symbole (78-Bit-Nutzlast) → 63 Codewort-Symbole.
 * q65c_decode: Energien s3[63][LL] (LL = 64·(2 + 2^submode), Bin 64 = Symbolwert 0) → 13 Symbole.
 *   Rückgabe ≥ 0 bei Erfolg (Zahl der Iterationen), < 0 bei Fehler (-2: nicht dekodiert, -3: CRC).
 */
#include <stdlib.h>
#include <string.h>

#include "q65.h"
#include "qra15_65_64_irr_e23.h"

static q65_codec_ds codec;
static int bereit = 0;

static int init(void) {
    if (!bereit) {
        if (q65_init(&codec, &qra15_65_64_irr_e23) < 0) return -1;
        bereit = 1;
    }
    return 0;
}

int q65c_encode(const int *x13, int *y63) {
    if (init() < 0) return -1;
    return q65_encode(&codec, y63, x13);
}

int q65c_decode(const float *s3, int submode, float b90ts, int fading_model, int maxiters, int *x13, float *esnodb) {
    if (init() < 0) return -1;
    float prob[64 * 63];
    int ap_maske[13] = {0}, ap_symbole[13] = {0}, y[63];
    int rc = q65_intrinsics_fastfading(&codec, prob, s3, submode, b90ts, fading_model);
    if (rc < 0) return rc;
    rc = q65_decode(&codec, y, x13, prob, ap_maske, ap_symbole, maxiters);
    if (rc < 0) return rc;
    float e = 0.0f;
    if (q65_esnodb_fastfading(&codec, &e, y, s3) >= 0 && esnodb) *esnodb = e;
    return rc;
}
