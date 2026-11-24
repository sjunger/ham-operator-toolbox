/* DATV-Hilfskerne für HAM Operator Toolbox (GPL-3.0): Viterbi für den DVB-Faltungscode (K = 7, 64 Zustände)
 * mit weichen Entscheidungen und Auslassungen (Punktierung), die QPSK-Trägerregelung und die
 * Reed-Solomon-Korrektur RS(204,188).
 *
 * Weiche Werte: int8, positiv = Bit 0 wahrscheinlich, 0 = ausgelassen. Kosten eines Zweigs mit erwartetem
 * Bit b: 127 − s (b = 0) bzw. 127 + s (b = 1). Harte Bits als ±127 ergeben genau die Hamming-Metrik
 * (×254, gleicher Versatz für alle Zweige) – dieselben Entscheidungen wie der harte Viterbi.
 *
 * Die Ausgabetabelle (Zustand, Bit) → (X, Y) kommt aus Python (dvbs.py), damit Code und Kern nicht
 * auseinanderlaufen. Zustand = letzte 6 Bits, Folgezustand = ((alt << 1) | bit) & 63.
 * Gleichstand: der kleinere Vorgänger gewinnt (wie die bisherige Python-Fassung).
 */

#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define NZ 64
#define GROSS 100000000

/* Vorzeichen der Zweigkosten je Schmetterling: Vorgänger i bzw. i + 32, Bit 0 bzw. 1 → Ziel 2i bzw. 2i + 1.
 * Kosten = 254 + sx·x + sy·y mit sx = +1, wenn das erwartete X-Bit 1 ist, sonst −1 (ebenso Y). */
typedef struct {
    int16_t ax0[32], ay0[32], bx0[32], by0[32];   /* Vorgänger i,      Bit 0 / 1 */
    int16_t ax1[32], ay1[32], bx1[32], by1[32];   /* Vorgänger i + 32, Bit 0 / 1 */
} Zweige;

static void zweige(const int8_t *ausg, Zweige *zw)
{
    for (int i = 0; i < 32; i++) {
        const int8_t *a0 = ausg + (i * 2 + 0) * 2, *a1 = ausg + (i * 2 + 1) * 2;
        const int8_t *b0 = ausg + ((i + 32) * 2 + 0) * 2, *b1 = ausg + ((i + 32) * 2 + 1) * 2;
        zw->ax0[i] = a0[0] ? 1 : -1; zw->ay0[i] = a0[1] ? 1 : -1;
        zw->bx0[i] = a1[0] ? 1 : -1; zw->by0[i] = a1[1] ? 1 : -1;
        zw->ax1[i] = b0[0] ? 1 : -1; zw->ay1[i] = b0[1] ? 1 : -1;
        zw->bx1[i] = b1[0] ? 1 : -1; zw->by1[i] = b1[1] ? 1 : -1;
    }
}

/* Ein Schritt in Schmetterlingsform (für SIMD): neue Metrik und Entscheidung (1 = Vorgänger i + 32) je Ziel.
 * Gleichstand: der kleinere Vorgänger gewinnt. */
static inline void schritt(const int32_t *alt, int32_t *neu, uint8_t *entsch, const Zweige *zw, int8_t x, int8_t y)
{
    int32_t n0[32], n1[32];
    uint8_t e0[32], e1[32];
    int32_t mini = INT32_MAX;
    for (int i = 0; i < 32; i++) {
        int32_t p0 = alt[i] + 254 + zw->ax0[i] * x + zw->ay0[i] * y;        /* i      → 2i     */
        int32_t q0 = alt[i + 32] + 254 + zw->ax1[i] * x + zw->ay1[i] * y;   /* i + 32 → 2i     */
        int32_t p1 = alt[i] + 254 + zw->bx0[i] * x + zw->by0[i] * y;        /* i      → 2i + 1 */
        int32_t q1 = alt[i + 32] + 254 + zw->bx1[i] * x + zw->by1[i] * y;   /* i + 32 → 2i + 1 */
        e0[i] = q0 < p0;
        e1[i] = q1 < p1;
        n0[i] = q0 < p0 ? q0 : p0;
        n1[i] = q1 < p1 ? q1 : p1;
    }
    for (int i = 0; i < 32; i++) {
        mini = n0[i] < mini ? n0[i] : mini;
        mini = n1[i] < mini ? n1[i] : mini;
    }
    for (int i = 0; i < 32; i++) {
        neu[2 * i] = n0[i] - mini;
        neu[2 * i + 1] = n1[i] - mini;
        entsch[2 * i] = e0[i];
        entsch[2 * i + 1] = e1[i];
    }
}

static int bester(const int32_t *m)
{
    int b = 0;
    for (int z = 1; z < NZ; z++) if (m[z] < m[b]) b = z;
    return b;
}

/* Rückverfolgung über n Schritte ab Zustand st; schreibt n Bits nach bits (falls nicht NULL). */
static int zurueck(const uint8_t *entsch, long n, int st, uint8_t *bits)
{
    for (long t = n - 1; t >= 0; t--) {
        if (bits) bits[t] = (uint8_t)(st & 1);
        st = (st >> 1) | (entsch[t * NZ + st] ? 32 : 0);
    }
    return st;
}

/* Ganzer Block mit vollständiger Rückverfolgung; Start im Zustand 0. x/y: 0, 1 oder −1 (ausgelassen). */
int datv_viterbi_block(const int8_t *x, const int8_t *y, long n, const int8_t *ausg, uint8_t *bits)
{
    int32_t m[2][NZ];
    Zweige zw;
    zweige(ausg, &zw);
    for (int z = 0; z < NZ; z++) m[0][z] = GROSS;
    m[0][0] = 0;
    uint8_t *entsch = malloc((size_t)(n > 0 ? n : 1) * NZ);
    if (!entsch) return -1;
    for (long t = 0; t < n; t++) schritt(m[t & 1], m[(t + 1) & 1], entsch + t * NZ, &zw, x[t], y[t]);
    zurueck(entsch, n, bester(m[n & 1]), bits);
    free(entsch);
    return 0;
}

/* --- Fortlaufender Dekoder: Bits erscheinen mit der Verzögerung `tiefe` ----------------------------- */
typedef struct {
    Zweige zw;
    int32_t m[NZ];
    uint8_t *entsch;
    long n, platz, tiefe;
} Viterbi;

Viterbi *datv_viterbi_neu(const int8_t *ausg, long tiefe)
{
    Viterbi *v = calloc(1, sizeof(Viterbi));
    if (!v) return NULL;
    zweige(ausg, &v->zw);
    for (int z = 0; z < NZ; z++) v->m[z] = GROSS;
    v->m[0] = 0;
    v->tiefe = tiefe;
    return v;
}

void datv_viterbi_frei(Viterbi *v)
{
    if (v) { free(v->entsch); free(v); }
}

/* n Schritte verarbeiten; liefert die Zahl der ausgegebenen Bits (höchstens n + bisher zurückgehaltene). */
long datv_viterbi_weiter(Viterbi *v, const int8_t *x, const int8_t *y, long n, uint8_t *bits)
{
    if (v->n + n > v->platz) {
        long p = (v->n + n) * 2;
        uint8_t *e = realloc(v->entsch, (size_t)p * NZ);
        if (!e) return -1;
        v->entsch = e;
        v->platz = p;
    }
    int32_t tmp[NZ];
    for (long t = 0; t < n; t++) {
        schritt(v->m, tmp, v->entsch + (v->n + t) * NZ, &v->zw, x[t], y[t]);
        memcpy(v->m, tmp, sizeof tmp);
    }
    v->n += n;
    long aus = v->n - v->tiefe;
    if (aus <= 0) return 0;
    /* vom besten Zustand über die zurückgehaltenen Schritte zurück, dann die älteren ausgeben */
    int st = bester(v->m);
    for (long t = v->n - 1; t >= aus; t--) st = (st >> 1) | (v->entsch[t * NZ + st] ? 32 : 0);
    zurueck(v->entsch, aus, st, bits);
    memmove(v->entsch, v->entsch + aus * NZ, (size_t)v->tiefe * NZ);
    v->n = v->tiefe;
    return aus;
}

/* --- QPSK-Trägerregelung (entscheidungsgestützte PLL 2. Ordnung) ------------------------------------ */
/* Dreht die Symbole s (re, im verschachtelt) an Ort und Stelle; Zustand phase/freq wird fortgeschrieben. */
void datv_qpsk_pll(double *s, long n, double *phase, double *freq, double k_f, double k_p)
{
    const double r = 0.70710678118654752;
    double ph = *phase, fr = *freq;
    for (long i = 0; i < n; i++) {
        double c = cos(ph), si = sin(ph);
        double re = s[2 * i] * c + s[2 * i + 1] * si;
        double im = s[2 * i + 1] * c - s[2 * i] * si;
        s[2 * i] = re;
        s[2 * i + 1] = im;
        double dr = (re > 0) - (re < 0), di = (im > 0) - (im < 0);
        dr *= r; di *= r;
        /* Winkel von w · conj(d) */
        double fehler = atan2(im * dr - re * di, re * dr + im * di);
        fr += k_f * fehler;
        ph += fr + k_p * fehler;
    }
    *phase = ph;
    *freq = fr;
}

/* --- Reed-Solomon RS(204,188, t = 8), verkürzt aus RS(255,239) --------------------------------------
 * GF(256) mit p(x) = x^8+x^4+x^3+x^2+1, Nullstellen α^0 … α^15. block[0] ist der höchste Koeffizient.
 * Korrigiert an Ort und Stelle; liefert die Zahl korrigierter Bytes oder −1 (nicht korrigierbar). */
static uint8_t gexp[512];
static int glog[256], g_bereit;

static void gf_init(void)
{
    if (g_bereit) return;
    int x = 1;
    for (int i = 0; i < 255; i++) {
        gexp[i] = (uint8_t)x;
        glog[x] = i;
        x <<= 1;
        if (x & 0x100) x ^= 0x11D;
    }
    for (int i = 255; i < 512; i++) gexp[i] = gexp[i - 255];
    g_bereit = 1;
}

static inline uint8_t gmul(uint8_t a, uint8_t b) { return (a && b) ? gexp[glog[a] + glog[b]] : 0; }
static inline uint8_t ginv(uint8_t a) { return gexp[255 - glog[a]]; }

#define RS_N 204
#define RS_2T 16

int datv_rs_dekodieren(uint8_t *block)
{
    gf_init();
    uint8_t s[RS_2T];
    int alle_null = 1;
    for (int i = 0; i < RS_2T; i++) {
        uint8_t v = 0;
        for (int j = 0; j < RS_N; j++) v = (uint8_t)(gmul(v, gexp[i]) ^ block[j]);
        s[i] = v;
        if (v) alle_null = 0;
    }
    if (alle_null) return 0;
    /* Berlekamp-Massey: Fehlerortungspolynom lam (lam[0] = 1) */
    uint8_t lam[RS_2T + 1] = {1}, b[RS_2T + 1] = {1}, t[RS_2T + 1];
    int l = 0, m = 1;
    uint8_t bb = 1;
    for (int r = 0; r < RS_2T; r++) {
        uint8_t d = s[r];
        for (int i = 1; i <= l; i++) d ^= gmul(lam[i], s[r - i]);
        if (d == 0) { m++; continue; }
        uint8_t f = gmul(d, ginv(bb));
        memcpy(t, lam, sizeof t);
        for (int i = 0; i + m <= RS_2T; i++) lam[i + m] ^= gmul(f, b[i]);
        if (2 * l <= r) {
            l = r + 1 - l;
            memcpy(b, t, sizeof b);
            bb = d;
            m = 1;
        } else m++;
    }
    if (l > RS_2T / 2) return -1;
    /* Fehlerwertpolynom om = s·lam mod x^16 */
    uint8_t om[RS_2T] = {0};
    for (int i = 0; i < RS_2T; i++)
        for (int j = 0; j <= i && j <= l; j++) om[i] ^= gmul(s[i - j], lam[j]);
    /* Chien-Suche über die 204 echten Stellen, Forney (fcr = 0): e = X · om(X⁻¹) / lam'(X⁻¹) */
    int pos[RS_2T / 2], n = 0;
    uint8_t wert[RS_2T / 2];
    for (int j = 0; j < RS_N; j++) {
        int grad = RS_N - 1 - j;
        uint8_t xi = gexp[(255 - grad) % 255];                       /* X⁻¹ */
        uint8_t v = 0, p = 1;
        for (int i = 0; i <= l; i++) { v ^= gmul(lam[i], p); p = gmul(p, xi); }
        if (v) continue;
        if (n == l) return -1;
        uint8_t o = 0, abl = 0;
        p = 1;
        for (int i = 0; i < RS_2T; i++) { o ^= gmul(om[i], p); p = gmul(p, xi); }
        p = 1;                                                        /* lam'(x) = Σ ungerade i: lam[i] x^(i−1) */
        uint8_t xi2 = gmul(xi, xi);
        for (int i = 1; i <= l; i += 2) { abl ^= gmul(lam[i], p); p = gmul(p, xi2); }
        if (!abl) return -1;
        pos[n] = j;
        wert[n] = gmul(gmul(gexp[grad], o), ginv(abl));
        n++;
    }
    if (n != l) return -1;                                            /* Fehler im verkürzten Teil → unbrauchbar */
    for (int k = 0; k < n; k++) block[pos[k]] ^= wert[k];
    return n;
}

/* RS-Kodierung: 188 Byte → 204 Byte (16 Prüfbytes), Generator Π (x − α^i), i = 0 … 15, wie dvbs.py. */
static uint8_t g_gen[RS_2T + 1];
static int g_gen_bereit;

static void gen_init(void)
{
    if (g_gen_bereit) return;
    gf_init();
    uint8_t g[RS_2T + 1] = {1};
    int laenge = 1;
    for (int i = 0; i < RS_2T; i++) {
        uint8_t neu[RS_2T + 1] = {0};
        memcpy(neu, g, (size_t)laenge);
        for (int j = 0; j < laenge; j++) neu[j + 1] ^= gmul(g[j], gexp[i]);
        laenge++;
        memcpy(g, neu, sizeof g);
    }
    memcpy(g_gen, g, sizeof g_gen);
    g_gen_bereit = 1;
}

void datv_rs_kodieren(const uint8_t *paket, uint8_t *wort, long n_pakete)
{
    gen_init();
    for (long k = 0; k < n_pakete; k++) {
        const uint8_t *p = paket + k * 188;
        uint8_t *w = wort + k * RS_N;
        uint8_t rest[RS_2T] = {0};
        for (int i = 0; i < 188; i++) {
            uint8_t f = p[i] ^ rest[0];
            memmove(rest, rest + 1, RS_2T - 1);
            rest[RS_2T - 1] = 0;
            if (f)
                for (int j = 0; j < RS_2T; j++) rest[j] ^= gmul(g_gen[j + 1], f);
        }
        memcpy(w, p, 188);
        memcpy(w + 188, rest, RS_2T);
    }
}
