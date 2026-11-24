/* DATV-Hilfskerne für HAM Operator Toolbox (GPL-3.0): Viterbi für den DVB-Faltungscode (K = 7, 64 Zustände)
 * mit harten Entscheidungen und Auslassungen (Punktierung), die QPSK-Trägerregelung und die
 * Reed-Solomon-Korrektur RS(204,188).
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
#define GROSS 1000000000LL

/* Ein Schritt: neue Metrik und Entscheidung (Vorgänger-Hochbit) je Zielzustand. */
static inline void schritt(const int64_t *alt, int64_t *neu, uint8_t *entsch, const int8_t *ausg, int8_t x, int8_t y)
{
    int64_t mini = INT64_MAX;
    for (int z = 0; z < NZ; z++) {
        int b = z & 1;
        int a0 = z >> 1, a1 = a0 | 32;
        const int8_t *o0 = ausg + (a0 * 2 + b) * 2, *o1 = ausg + (a1 * 2 + b) * 2;
        int64_t k0 = alt[a0], k1 = alt[a1];
        if (x >= 0) { k0 += o0[0] != x; k1 += o1[0] != x; }
        if (y >= 0) { k0 += o0[1] != y; k1 += o1[1] != y; }
        if (k1 < k0) { neu[z] = k1; entsch[z] = 1; } else { neu[z] = k0; entsch[z] = 0; }
        if (neu[z] < mini) mini = neu[z];
    }
    for (int z = 0; z < NZ; z++) neu[z] -= mini;
}

static int bester(const int64_t *m)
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
    int64_t m[2][NZ];
    for (int z = 0; z < NZ; z++) m[0][z] = GROSS;
    m[0][0] = 0;
    uint8_t *entsch = malloc((size_t)(n > 0 ? n : 1) * NZ);
    if (!entsch) return -1;
    for (long t = 0; t < n; t++) schritt(m[t & 1], m[(t + 1) & 1], entsch + t * NZ, ausg, x[t], y[t]);
    zurueck(entsch, n, bester(m[n & 1]), bits);
    free(entsch);
    return 0;
}

/* --- Fortlaufender Dekoder: Bits erscheinen mit der Verzögerung `tiefe` ----------------------------- */
typedef struct {
    int8_t ausg[NZ * 2 * 2];
    int64_t m[NZ];
    uint8_t *entsch;
    long n, platz, tiefe;
} Viterbi;

Viterbi *datv_viterbi_neu(const int8_t *ausg, long tiefe)
{
    Viterbi *v = calloc(1, sizeof(Viterbi));
    if (!v) return NULL;
    memcpy(v->ausg, ausg, sizeof v->ausg);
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
    int64_t tmp[NZ];
    for (long t = 0; t < n; t++) {
        schritt(v->m, tmp, v->entsch + (v->n + t) * NZ, v->ausg, x[t], y[t]);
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
