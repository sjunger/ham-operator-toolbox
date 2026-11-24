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
#define GROSS 16000   /* unerreichbare Startzustände: > 6 · 510 (nach 6 Schritten ist jeder erreicht) */

/* Vorzeichen der Zweigkosten je Schmetterling: Vorgänger i bzw. i + 32, Bit 0 bzw. 1 → Ziel 2i bzw. 2i + 1.
 * Kosten = 254 + sx·x + sy·y mit sx = +1, wenn das erwartete X-Bit 1 ist, sonst −1 (ebenso Y). */
typedef struct {
    int16_t ax0[32], ay0[32], bx0[32], by0[32];   /* Vorgänger i,      Bit 0 / 1 */
    int16_t ax1[32], ay1[32], bx1[32], by1[32];   /* Vorgänger i + 32, Bit 0 / 1 */
} Zweige;

/* Liefert 0, wenn die Ausgabetabelle die Komplement-Eigenschaft hat (sonst ist der Kern nicht anwendbar). */
static int zweige(const int8_t *ausg, Zweige *zw)
{
    for (int i = 0; i < 32; i++) {
        const int8_t *a0 = ausg + (i * 2) * 2, *a1 = ausg + (i * 2 + 1) * 2;
        const int8_t *b0 = ausg + ((i + 32) * 2) * 2, *b1 = ausg + ((i + 32) * 2 + 1) * 2;
        if (b0[0] != 1 - a0[0] || b0[1] != 1 - a0[1] || a1[0] != 1 - a0[0] || a1[1] != 1 - a0[1] ||
            b1[0] != a0[0] || b1[1] != a0[1]) return -1;
    }
    for (int i = 0; i < 32; i++) {
        const int8_t *a0 = ausg + (i * 2 + 0) * 2, *a1 = ausg + (i * 2 + 1) * 2;
        const int8_t *b0 = ausg + ((i + 32) * 2 + 0) * 2, *b1 = ausg + ((i + 32) * 2 + 1) * 2;
        zw->ax0[i] = a0[0] ? 1 : -1; zw->ay0[i] = a0[1] ? 1 : -1;
        zw->bx0[i] = a1[0] ? 1 : -1; zw->by0[i] = a1[1] ? 1 : -1;
        zw->ax1[i] = b0[0] ? 1 : -1; zw->ay1[i] = b0[1] ? 1 : -1;
        zw->bx1[i] = b1[0] ? 1 : -1; zw->by1[i] = b1[1] ? 1 : -1;
    }
    return 0;
}

/* Ein Schritt in Schmetterlingsform, 16-Bit-Metriken (für SIMD). Beim DVB-Code (beide Generatoren mit
 * erstem und letztem Abgriff) sind die Zweigkosten im Schmetterling komplementär: m = Kosten(i → 2i),
 * Kosten(i + 32 → 2i) = Kosten(i → 2i + 1) = 508 − m, Kosten(i + 32 → 2i + 1) = m (beim Anlegen geprüft).
 * Normiert wird nur jeden NORM. Schritt (Abzug des Minimums ändert keine Entscheidung): die Metriken bleiben
 * unter GROSS + NORM · 510 < 32768. Entscheidung 1 = Vorgänger i + 32; Gleichstand: der kleinere gewinnt. */
#define NORM 8
static inline void schritt(const int16_t *alt, int16_t *neu, uint8_t *entsch, const Zweige *zw, int8_t x, int8_t y,
                           int normieren)
{
    int16_t n0[32], n1[32], bm[32];
    uint8_t e0[32], e1[32];
    const int16_t xx = x, yy = y;
    for (int i = 0; i < 32; i++) bm[i] = (int16_t)(254 + zw->ax0[i] * xx + zw->ay0[i] * yy);
    for (int i = 0; i < 32; i++) {
        int16_t m = bm[i], k = (int16_t)(508 - m);
        int16_t p0 = (int16_t)(alt[i] + m), q0 = (int16_t)(alt[i + 32] + k);
        int16_t p1 = (int16_t)(alt[i] + k), q1 = (int16_t)(alt[i + 32] + m);
        e0[i] = q0 < p0;
        e1[i] = q1 < p1;
        n0[i] = q0 < p0 ? q0 : p0;
        n1[i] = q1 < p1 ? q1 : p1;
    }
    int16_t mini = 0;
    if (normieren) {
        int16_t mm[32];
        for (int i = 0; i < 32; i++) mm[i] = n0[i] < n1[i] ? n0[i] : n1[i];
        mini = INT16_MAX;
        for (int i = 0; i < 32; i++) mini = mm[i] < mini ? mm[i] : mini;
    }
    for (int i = 0; i < 32; i++) {
        neu[2 * i] = (int16_t)(n0[i] - mini);
        neu[2 * i + 1] = (int16_t)(n1[i] - mini);
        entsch[2 * i] = e0[i];
        entsch[2 * i + 1] = e1[i];
    }
}

static int bester(const int16_t *m)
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
    int16_t m[2][NZ];
    Zweige zw;
    if (zweige(ausg, &zw)) return -2;
    for (int z = 0; z < NZ; z++) m[0][z] = GROSS;
    m[0][0] = 0;
    uint8_t *entsch = malloc((size_t)(n > 0 ? n : 1) * NZ);
    if (!entsch) return -1;
    for (long t = 0; t < n; t++) schritt(m[t & 1], m[(t + 1) & 1], entsch + t * NZ, &zw, x[t], y[t], t % NORM == 0);
    zurueck(entsch, n, bester(m[n & 1]), bits);
    free(entsch);
    return 0;
}

/* --- Fortlaufender Dekoder: Bits erscheinen mit der Verzögerung `tiefe` ----------------------------- */
typedef struct {
    Zweige zw;
    int16_t m[NZ];
    long schritte;
    uint8_t *entsch;
    long n, platz, tiefe;
} Viterbi;

Viterbi *datv_viterbi_neu(const int8_t *ausg, long tiefe)
{
    Viterbi *v = calloc(1, sizeof(Viterbi));
    if (!v) return NULL;
    if (zweige(ausg, &v->zw)) { free(v); return NULL; }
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
    int16_t tmp[NZ];
    for (long t = 0; t < n; t++) {
        schritt(v->m, tmp, v->entsch + (v->n + t) * NZ, &v->zw, x[t], y[t], (v->schritte++ % NORM) == 0);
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

/* --- Vorstufe: Gleichanteil-Sperre, Oszillator, Polyphasen-Umtaster (L/M), optional FIR (RRC) ----------
 * Eingang: komplexe Samples als float-Paare (I, Q). Ausgang: float-Paare bei rate·L/M, Zustand fortlaufend. */
#define BAHNEN 8   /* Teilsummen je Skalarprodukt: unabhängig → vektorisierbar ohne Umstellen der Summe */

static inline float skalar(const float *a, const float *b, int n)   /* n Vielfaches von BAHNEN */
{
    float s[BAHNEN] = {0};
    for (int j = 0; j < n; j += BAHNEN)
        for (int u = 0; u < BAHNEN; u++) s[u] += a[j + u] * b[j + u];
    float r = 0;
    for (int u = 0; u < BAHNEN; u++) r += s[u];
    return r;
}

typedef struct {
    int l, m;
    float *tp;           /* Polyphasen-Koeffizienten: je Phase q_lang Werte, umgedreht, vorn mit Nullen */
    int q_lang;
    float *f;            /* FIR am Ausgang (z. B. RRC), umgedreht, vorn mit Nullen auf f_lang */
    int nf, f_lang;
    double dc_r;
    double dc_xr, dc_xi, dc_yr, dc_yi;
    double or_, oi, sr, si;   /* Oszillator (Drehzeiger) und Schritt */
    long osz_n;
    float *xr, *xi;      /* Eingangsvorrat (Geschichte + neu), getrennt nach I und Q */
    long nx, platz, x0;  /* xr[0] hat den absoluten Index x0 */
    long t;              /* nächster Ausgang in der hochgetasteten Zeitachse */
    float *fr, *fi;      /* FIR-Ringpuffer, doppelt lang (zusammenhängendes Fenster ohne Umkopieren) */
    int fpos;
} Vorstufe;

static int aufrunden(int n) { return (n + BAHNEN - 1) / BAHNEN * BAHNEN; }

Vorstufe *datv_vorstufe_neu(int l, int m, const float *h, int nh, const float *f, int nf, double dc_r,
                            double osz_hz, double rate)
{
    Vorstufe *v = calloc(1, sizeof(Vorstufe));
    if (!v) return NULL;
    v->l = l; v->m = m; v->nf = nf; v->dc_r = dc_r;
    v->q_lang = aufrunden((nh + l - 1) / l);
    v->tp = calloc((size_t)(l * v->q_lang), sizeof(float));
    v->f_lang = aufrunden(nf > 0 ? nf : 1);
    v->f = calloc((size_t)v->f_lang, sizeof(float));
    v->fr = calloc((size_t)(2 * v->f_lang), sizeof(float));
    v->fi = calloc((size_t)(2 * v->f_lang), sizeof(float));
    if (!v->tp || !v->f || !v->fr || !v->fi) return NULL;
    /* Phase p: Ausgang = Σ_q h[p + q·l] · x[ihi − q]; umgedreht abgelegt: tp[p][q_lang − 1 − q] */
    for (int p = 0; p < l; p++)
        for (int q = 0; p + q * l < nh; q++) v->tp[p * v->q_lang + v->q_lang - 1 - q] = h[p + q * l];
    for (int j = 0; j < nf; j++) v->f[v->f_lang - 1 - j] = f[j];      /* f[0] wirkt auf das jüngste Sample */
    v->or_ = 1.0; v->oi = 0.0;
    v->sr = cos(-2.0 * M_PI * osz_hz / rate);
    v->si = sin(-2.0 * M_PI * osz_hz / rate);
    long vor = v->q_lang;                                         /* Nullen vor dem Beginn */
    v->platz = vor + 1;
    v->xr = calloc((size_t)v->platz, sizeof(float));
    v->xi = calloc((size_t)v->platz, sizeof(float));
    v->nx = vor;
    v->x0 = -vor;
    return v;
}

void datv_vorstufe_frei(Vorstufe *v)
{
    if (v) { free(v->tp); free(v->f); free(v->fr); free(v->fi); free(v->xr); free(v->xi); free(v); }
}

/* n Eingangssamples (I, Q) verarbeiten; schreibt höchstens max_aus Ausgänge (I, Q), liefert deren Zahl. */
long datv_vorstufe(Vorstufe *v, const float *ein, long n, float *aus, long max_aus)
{
    if (v->nx + n > v->platz) {
        long p = (v->nx + n) * 2;
        float *xr = realloc(v->xr, sizeof(float) * (size_t)p), *xi;
        if (!xr) return -1;
        v->xr = xr;
        xi = realloc(v->xi, sizeof(float) * (size_t)p);
        if (!xi) return -1;
        v->xi = xi;
        v->platz = p;
    }
    /* Gleichanteil-Sperre und Mischen */
    double xr1 = v->dc_xr, xi1 = v->dc_xi, yr1 = v->dc_yr, yi1 = v->dc_yi, r = v->dc_r;
    double or_ = v->or_, oi = v->oi;
    float *nr = v->xr + v->nx, *ni = v->xi + v->nx;
    for (long i = 0; i < n; i++) {
        double sr = ein[2 * i], si = ein[2 * i + 1];
        double yr = sr - xr1 + r * yr1, yi = si - xi1 + r * yi1;
        xr1 = sr; xi1 = si; yr1 = yr; yi1 = yi;
        nr[i] = (float)(yr * or_ - yi * oi);
        ni[i] = (float)(yr * oi + yi * or_);
        double t = or_ * v->sr - oi * v->si;
        oi = or_ * v->si + oi * v->sr;
        or_ = t;
        if (++v->osz_n == 4096) { double b = sqrt(or_ * or_ + oi * oi); or_ /= b; oi /= b; v->osz_n = 0; }
    }
    v->dc_xr = xr1; v->dc_xi = xi1; v->dc_yr = yr1; v->dc_yi = yi1; v->or_ = or_; v->oi = oi;
    v->nx += n;
    long ende = v->x0 + v->nx;                  /* erster nicht vorhandener absoluter Index */
    long k = 0;
    const int l = v->l, ql = v->q_lang, nf = v->nf, fl = v->f_lang;
    while (k < max_aus) {
        long ihi = v->t / l;                    /* jüngstes beteiligtes Eingangssample */
        if (ihi >= ende) break;
        int p = (int)(v->t - ihi * l);
        long a = ihi - v->x0 - (ql - 1);        /* ältestes Sample des Fensters */
        float ar = skalar(v->tp + p * ql, v->xr + a, ql);
        float ai = skalar(v->tp + p * ql, v->xi + a, ql);
        v->t += v->m;
        if (nf > 0) {                           /* FIR am Ausgang über den doppelten Ringpuffer */
            v->fr[v->fpos] = v->fr[v->fpos + fl] = ar;
            v->fi[v->fpos] = v->fi[v->fpos + fl] = ai;
            v->fpos = (v->fpos + 1) % fl;       /* ältestes Sample steht jetzt bei fpos */
            ar = skalar(v->f, v->fr + v->fpos, fl);
            ai = skalar(v->f, v->fi + v->fpos, fl);
        }
        aus[2 * k] = ar;
        aus[2 * k + 1] = ai;
        k++;
    }
    /* Geschichte kürzen: gebraucht ab (t / l) − q_lang */
    long weg = v->t / l - ql - v->x0;
    if (weg > 0) {
        memmove(v->xr, v->xr + weg, sizeof(float) * (size_t)(v->nx - weg));
        memmove(v->xi, v->xi + weg, sizeof(float) * (size_t)(v->nx - weg));
        v->nx -= weg;
        v->x0 += weg;
    }
    return k;
}

/* --- DVB-T: Zellen eines OFDM-Symbols → weiche Werte (float), entschachtelt ------------------------------
 * zr/zi: entzerrte Datenzellen (nc), g: |H|² je Zelle. Je Bit e (MSB zuerst): achse[e] (0 = I, 1 = Q),
 * stufen[e·nlev + s] und eins[e·nlev + s] (Bit = 1 auf dieser Stufe). Max-Log-LLR (positiv = Bit 0) × g.
 * Symbolentschachtelung: gerade Symbole lw[j] = llr[h[j]], ungerade lw[h[j]] = llr[j].
 * Bitentschachtelung je 126er-Block: aus[blk·126·v + j·v + kk] = lw[blk·126 + bit_idx[kk·126 + j]][perm[kk]].
 * Liefert die Fehlerleistung Σ|z − nächster Punkt|² und die Signalleistung Σ|nächster Punkt|² über fehler[2]. */
void datv_dvbt_weich(const float *zr, const float *zi, const float *g, int nc, int v, const int8_t *achse,
                     const float *stufen, const uint8_t *eins, int nlev, const int32_t *h, int ungerade,
                     const int32_t *bit_idx, const int32_t *perm, float *llr, float *lw, float *aus, double *fehler)
{
    double f = 0, s = 0;
    for (int c = 0; c < nc; c++) {
        float ko[2] = {zr[c], zi[c]};
        float naechst[2] = {0, 0}, best[2] = {1e30f, 1e30f};
        for (int e = 0; e < v; e++) {
            const float *st = stufen + e * nlev;
            const uint8_t *ei = eins + e * nlev;
            float x = ko[(int)achse[e]];
            float m0 = 1e30f, m1 = 1e30f;
            for (int k = 0; k < nlev; k++) {
                float d = (x - st[k]) * (x - st[k]);
                if (ei[k]) { if (d < m1) m1 = d; } else { if (d < m0) m0 = d; }
                if (d < best[(int)achse[e]]) { best[(int)achse[e]] = d; naechst[(int)achse[e]] = st[k]; }
            }
            llr[c * v + e] = (m1 - m0) * g[c];
        }
        f += best[0] + best[1];
        s += naechst[0] * naechst[0] + naechst[1] * naechst[1];
    }
    fehler[0] = f;
    fehler[1] = s;
    for (int j = 0; j < nc; j++) {
        if (ungerade) memcpy(lw + (long)h[j] * v, llr + (long)j * v, sizeof(float) * (size_t)v);
        else memcpy(lw + (long)j * v, llr + (long)h[j] * v, sizeof(float) * (size_t)v);
    }
    int bloecke = nc / 126;
    for (int b = 0; b < bloecke; b++)
        for (int j = 0; j < 126; j++)
            for (int kk = 0; kk < v; kk++)
                aus[((long)b * 126 + j) * v + kk] = lw[((long)b * 126 + bit_idx[kk * 126 + j]) * v + perm[kk]];
}

/* --- LDPC (DVB-S2): normalisiertes Min-Sum mit Fluten, wie dvbs2_empfang.ldpc_dekodieren --------------------
 * Kanten nach Prüfknoten sortiert: Prüfknoten c umfasst die Kanten start[c] … start[c+1]−1, var[e] = Variable.
 * llr > 0 ⇒ Bit 0. hart: Ergebnisbits; m_vc, m_cv, summe: Arbeitsfelder (Kanten bzw. n).
 * Liefert die Zahl der Iterationen bis Syndrom null, sonst −1. */
int datv_ldpc(const float *llr, int n, const int32_t *start, int n_pruef, const int32_t *var, int iterationen,
              float faktor, uint8_t *hart, float *m_vc, float *m_cv, float *summe)
{
    int n_kanten = start[n_pruef];
    for (int e = 0; e < n_kanten; e++) m_vc[e] = llr[var[e]];
    for (int it = 1; it <= iterationen; it++) {
        for (int c = 0; c < n_pruef; c++) {
            int a = start[c], b = start[c + 1];
            float min1 = INFINITY, min2 = INFINITY;
            int anzahl = 0, neg = 0;
            for (int e = a; e < b; e++) {
                float w = fabsf(m_vc[e]);
                if (m_vc[e] < 0) neg ^= 1;
                if (w < min1) { min2 = min1; min1 = w; anzahl = 1; }
                else if (w == min1) anzahl++;
                else if (w < min2) min2 = w;
            }
            if (anzahl > 1) min2 = min1;
            for (int e = a; e < b; e++) {
                float w = fabsf(m_vc[e]);
                float betrag = (w == min1) ? min2 : min1;
                int s = neg ^ (m_vc[e] < 0);            /* Vorzeichenprodukt ohne die eigene Kante */
                m_cv[e] = faktor * (s ? -betrag : betrag);
            }
        }
        for (int i = 0; i < n; i++) summe[i] = llr[i];
        for (int e = 0; e < n_kanten; e++) summe[var[e]] += m_cv[e];
        for (int i = 0; i < n; i++) hart[i] = summe[i] < 0;
        int fehler = 0;
        for (int c = 0; c < n_pruef && !fehler; c++) {
            uint8_t s = 0;
            for (int e = start[c]; e < start[c + 1]; e++) s ^= hart[var[e]];
            fehler = s;
        }
        if (!fehler) return it;
        for (int e = 0; e < n_kanten; e++) m_vc[e] = summe[var[e]] - m_cv[e];
    }
    return -1;
}

/* --- DVB-S2-Senden: BCH-Kodierung und CRC-8 ---------------------------------------------------------------
 * BCH systematisch wie dvbs2.bch_kodieren: Register reg[0 … r−1] (reg[0] = höchster Grad), je Nachrichtenbit
 * rück = b ⊕ reg[0], Register eins nach vorn, bei rück ⊕ g[1 … r]. Hier als Mehrwort-Zahl (reg[i] ↔ Bit r−1−i). */
#define BCH_WORTE 4
void datv_bch_kodieren(const uint8_t *nachricht, long n, const uint8_t *g_hoch, int r, uint8_t *paritaet)
{
    uint64_t reg[BCH_WORTE] = {0}, g[BCH_WORTE] = {0};
    for (int i = 0; i < r; i++)
        if (g_hoch[1 + i]) g[(r - 1 - i) / 64] |= 1ULL << ((r - 1 - i) % 64);
    int oben = (r - 1) / 64, obit = (r - 1) % 64;
    uint64_t maske = obit == 63 ? ~0ULL : ((1ULL << (obit + 1)) - 1);
    for (long k = 0; k < n; k++) {
        int rueck = (nachricht[k] & 1) ^ (int)((reg[oben] >> obit) & 1);
        for (int w = oben; w > 0; w--) reg[w] = (reg[w] << 1) | (reg[w - 1] >> 63);
        reg[0] <<= 1;
        reg[oben] &= maske;
        if (rueck)
            for (int w = 0; w <= oben; w++) reg[w] ^= g[w];
    }
    for (int i = 0; i < r; i++) paritaet[i] = (uint8_t)((reg[(r - 1 - i) / 64] >> ((r - 1 - i) % 64)) & 1);
}

/* CRC-8, Polynom 0xD5, Startwert 0, MSB zuerst (wie dvbs2._crc8). */
int datv_crc8(const uint8_t *daten, long n)
{
    static uint8_t tab[256];
    static int bereit;
    if (!bereit) {
        for (int i = 0; i < 256; i++) {
            uint8_t c = (uint8_t)i;
            for (int b = 0; b < 8; b++) c = (c & 0x80) ? (uint8_t)((c << 1) ^ 0xD5) : (uint8_t)(c << 1);
            tab[i] = c;
        }
        bereit = 1;
    }
    uint8_t c = 0;
    for (long i = 0; i < n; i++) c = tab[c ^ daten[i]];
    return c;
}
