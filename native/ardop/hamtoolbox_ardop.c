/* Plattformschicht für das ARDOP-Modem ardopcf (MIT, siehe ardopcf/LICENSE): ersetzt Soundkarte, TCP-Ports,
 * Web-Oberfläche, Protokolldateien und PTT-Steuerung des Originals durch einen Datenstrom über stdin/stdout.
 *
 * Satz in beiden Richtungen: 1 Byte Art, 4 Byte Länge (little endian), Inhalt.
 *   Programm → Modem: 'A' Empfangston (int16 LE, 12 kHz) · 'C' Befehl (Text) · 'D' Nutzdaten zum Senden
 *                     'E' Aussendung beendet · 'S' Abgleich (kommt als 'S' zurück, sobald alles davor verarbeitet ist)
 *   Modem → Programm: 'T' Sendeton einer ganzen Aussendung · 'C' Antwort/Meldung (Text)
 *                     'D' Kennung (ARQ, FEC, ERR, IDF) und Empfangsdaten · 'R' Zustand + empfangener Rahmen
 *                     'X' gesendeter Rahmen · 'S' Abgleich
 * Ende von stdin beendet das Modem. Die Uhr des Modems läuft nach den angelieferten Abtastwerten, das Programm muss
 * also auch während der eigenen Aussendung Ton (Stille) liefern. */

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#ifdef WIN32
#include <windows.h>
#include <fcntl.h>
#include <io.h>
#else
#include <unistd.h>
#endif

#include "common/ardopcommon.h"
#include "rockliff/rrs.h"

extern int SampleNo;
extern int Number;
extern BOOL blnDISCRepeating;
extern int extraDelay;
void AddTrailer();
void ProcessNewSamples(short *Samples, int nSamples);
void ProcessCommandFromHost(char *strCMD);
void AddDataToDataToSend(UCHAR *bytNewData, int Len);
void DiscardOldSamples();
void ClearAllMixedSamples();
int add_noise(short *samples, unsigned int nSamples, short stddev);

/* --- vom Kern erwartete Größen --- */
short buffer[2][SendSize];
short InputNoiseStdDev = 0;
char CaptureDevice[80] = "STDIO";
char PlaybackDevice[80] = "STDIO";
char *CaptureDevices = CaptureDevice;
char *PlaybackDevices = PlaybackDevice;
BOOL UseLeftRX = TRUE, UseRightRX = TRUE, UseLeftTX = TRUE, UseRightTX = TRUE;
unsigned int PKTLEDTimer = 0;
UCHAR CurrentLevel = 0;
int WebGuiNumConnected = 0;
#ifdef WIN32
SOCKET TCPControlSock = INVALID_SOCKET, TCPDataSock = INVALID_SOCKET;
#else
int TCPControlSock = -1, TCPDataSock = -1;      /* der Kern schließt sie am Ende: -1 schadet nicht */
#endif

/* --- Datenstrom --- */
#define MAXSATZ (1u << 22)

static void schreibe(char art, const void *daten, uint32_t n)
{
	unsigned char k[5] = {(unsigned char)art, n & 255, (n >> 8) & 255, (n >> 16) & 255, (n >> 24) & 255};
	if (fwrite(k, 1, 5, stdout) != 5 || (n && fwrite(daten, 1, n, stdout) != n) || fflush(stdout))
		blnClosing = TRUE;
}

static short *fifo = NULL;                      /* angelieferter, noch nicht verarbeiteter Empfangston */
static size_t fifo_n = 0, fifo_max = 0;
static uint64_t angeliefert = 0;
static BOOL tx_fertig = FALSE;

struct satz { char art; uint32_t n; struct satz *weiter; unsigned char d[]; };
static struct satz *erster = NULL, *letzter = NULL;      /* wartende Befehle und Nutzdaten */

/* Einen Satz lesen (wartet). FALSE am Ende des Stroms. */
static BOOL lies(void)
{
	unsigned char k[5];
	if (fread(k, 1, 5, stdin) != 5) { blnClosing = TRUE; return FALSE; }
	uint32_t n = k[1] | (k[2] << 8) | (k[3] << 16) | ((uint32_t)k[4] << 24);
	if (n > MAXSATZ) { blnClosing = TRUE; return FALSE; }
	struct satz *s = malloc(sizeof(*s) + n + 1);
	if (!s || (n && fread(s->d, 1, n, stdin) != n)) { free(s); blnClosing = TRUE; return FALSE; }
	s->art = k[0]; s->n = n; s->weiter = NULL; s->d[n] = 0;
	switch (s->art) {
	case 'A': {
		size_t m = n / 2;
		if (fifo_n + m > fifo_max) {
			fifo_max = (fifo_n + m) * 2;
			fifo = realloc(fifo, fifo_max * sizeof(short));
			if (!fifo) abort();
		}
		memcpy(fifo + fifo_n, s->d, m * 2);
		fifo_n += m;
		angeliefert += m;
		break; }
	case 'E': tx_fertig = TRUE; break;
	case 'S': schreibe('S', s->d, n); break;
	case 'C': case 'D':
		if (letzter) letzter->weiter = s; else erster = s;
		letzter = s;
		return TRUE;
	}
	free(s);
	return TRUE;
}

unsigned int getTicks() { return (unsigned int)(angeliefert / 12); }

BOOL TCPHostInit() { return TRUE; }

void TCPHostPoll()
{
	static BOOL drin = FALSE;                   /* Befehle können selbst warten (txSleep) */
	if (drin) return;
	drin = TRUE;
	while (erster && !blnClosing) {
		struct satz *s = erster;
		erster = s->weiter;
		if (!erster) letzter = NULL;
		if (s->art == 'C') ProcessCommandFromHost((char *)s->d);
		else AddDataToDataToSend(s->d, (int)s->n);
		free(s);
	}
	drin = FALSE;
}

/* Warten heißt: auf Ton (also Zeit) vom Programm warten */
void txSleep(int mS)
{
	unsigned int ende = Now + (mS > 0 ? mS : 0);
	TCPHostPoll();
	while (!blnClosing && (int)(ende - Now) > 0) { if (!lies()) return; TCPHostPoll(); }
}

void PlatformSleep(int mS)
{
	(void)mS;
	if (fifo_n < ReceiveSize && !erster && !blnClosing) lies();
}

/* --- Ton --- */
int InitSound() { return TRUE; }

void PollReceivedSamples()
{
	size_t pos = 0;
	if (fifo_n < ReceiveSize) return;
	short block[ReceiveSize];
	memcpy(block, fifo, sizeof(block));         /* je Aufruf ein Block wie im Original */
	pos = ReceiveSize;
	fifo_n -= pos;
	memmove(fifo, fifo + pos, fifo_n * sizeof(short));
	add_noise(block, ReceiveSize, InputNoiseStdDev);
	if (Capturing) ProcessNewSamples(block, ReceiveSize);
}

static short *tx = NULL;
static size_t tx_n = 0, tx_max = 0;

unsigned short *SoundInit() { tx_n = 0; return (unsigned short *)&buffer[0][0]; }

short *SendtoCard(short *buf, int n)
{
	if (n > 0) {
		if (tx_n + n > tx_max) {
			tx_max = (tx_n + n) * 2;
			tx = realloc(tx, tx_max * sizeof(short));
			if (!tx) abort();
		}
		memcpy(tx + tx_n, buf, n * sizeof(short));
		tx_n += n;
	}
	return &buffer[0][0];
}

void StopCapture() { Capturing = FALSE; }
void StartTxWav() {}
void StartRxWav() {}

void StartCapture()
{
	Capturing = TRUE;
	DiscardOldSamples();
	ClearAllMixedSamples();
	State = SearchingForLeader;
}

BOOL KeyPTT(BOOL an)
{
	if (blnLastPTT && !an) dttStartRTMeasure = Now;
	SendCommandToHostQuiet(an ? "PTT TRUE" : "PTT FALSE");
	blnLastPTT = an;
	return TRUE;
}

void SoundFlush()
{
	AddTrailer();
	SendtoCard(&buffer[0][0], Number);
	unsigned int grenze = Now + (unsigned int)(tx_n / 12) + 30000;      /* falls das Programm das Ende nie meldet */
	tx_fertig = FALSE;
	schreibe('T', tx, (uint32_t)(tx_n * 2));
	tx_n = 0;
	while (!tx_fertig && !blnClosing && (int)(grenze - Now) > 0)
		if (!lies()) break;
	fifo_n = 0;                                 /* eigenes Signal nicht dekodieren */
	SoundIsPlaying = FALSE;
	if (blnEnbARQRpt > 0 || blnDISCRepeating) dttNextPlay = Now + intFrameRepeatInterval + extraDelay;
	KeyPTT(FALSE);
	StartCapture();
}

/* --- Meldungen an das Programm --- */
void TCPSendCommandToHost(char *t) { schreibe('C', t, (uint32_t)strlen(t)); }
void TCPSendCommandToHostQuiet(char *t) { TCPSendCommandToHost(t); }
void TCPQueueCommandToHost(char *t) { SendCommandToHost(t); }
void TCPSendReplyToHost(char *t) { SendCommandToHost(t); }

void TCPAddTagToDataAndSendToHost(UCHAR *d, char *kennung, int n)
{
	if (blnInitializing || n < 0) return;
	unsigned char *p = malloc((size_t)n + 3);
	if (!p) return;
	memcpy(p, kennung, 3);
	memcpy(p + 3, d, n);
	schreibe('D', p, (uint32_t)n + 3);
	free(p);
}

void DrawTXFrame(const char *f) { schreibe('X', f, (uint32_t)strlen(f)); }
void DrawTXMode(const char *m) { (void)m; }
void DrawRXFrame(int z, const char *f)
{
	char p[128];
	p[0] = (char)('0' + z);
	snprintf(p + 1, sizeof(p) - 1, "%s", f);
	schreibe('R', p, (uint32_t)strlen(p));
}
void DrawAxes(int q, char *m) { (void)q; (void)m; }
void DrawDecode(char *d) { (void)d; }
void clearDisplay() {}
void updateDisplay() {}
void mySetPixel(unsigned char x, unsigned char y, unsigned int f) { (void)x; (void)y; (void)f; }
void SetLED(int l, int z) { (void)l; (void)z; }
void printtick(char *m) { (void)m; }
int SendtoGUI(char t, unsigned char *m, int n) { (void)t; (void)m; (void)n; return 0; }
BOOL WriteCOMBlock(HANDLE fd, char *b, int n) { (void)fd; (void)b; (void)n; return FALSE; }
const char *PlatformSignalAbbreviation(int s) { (void)s; return ""; }

/* --- Web-Oberfläche des Originals: entfällt --- */
void WebguiInit() {}
void WebguiPoll() {}
int wg_send_hostdatat(int c, char *p, unsigned char *d, int n) { return 0; }
int wg_send_hostdatab(int c, char *p, unsigned char *d, int n) { return 0; }
int wg_send_hostmsg(int c, char t, unsigned char *s) { return 0; }
int wg_send_protocolmode(int c) { return 0; }
int wg_send_state(int c) { return 0; }
int wg_send_bandwidth(int c) { return 0; }
int wg_send_quality(int c, unsigned char q, unsigned int a, unsigned int b) { return 0; }
int wg_send_drivelevel(int c) { return 0; }
int wg_send_rcall(int c, const char *r) { return 0; }
int wg_send_mycall(int c, char *r) { return 0; }
int wg_send_txframet(int c, const char *f) { return 0; }
int wg_send_rxframet(int c, unsigned char z, const char *f) { return 0; }
int wg_send_irsled(int c, bool an) { return 0; }
int wg_send_issled(int c, bool an) { return 0; }
int wg_send_busy(int c, bool an) { return 0; }
int wg_send_fftdata(float *m, int n) { return 0; }

/* --- Protokolldateien des Originals: entfallen (keine Dateien neben dem Programm) --- */
ZF_LOG_DEFINE_GLOBAL_OUTPUT_LEVEL = ZF_LOG_NONE;
void _zf_log_write(const int l, const char *t, const char *f, ...) { (void)l; (void)t; (void)f; }
void _zf_log_write_mem(const int l, const char *t, const void *d, const unsigned n, const char *f, ...)
{ (void)l; (void)t; (void)d; (void)n; (void)f; }
void ardop_log_start(const bool an) { (void)an; }
void ardop_log_stop() {}
void ardop_log_enable_files(const bool an) { (void)an; }
bool ardop_log_is_enabled_files() { return false; }
bool ardop_log_set_directory(const char *const d) { (void)d; return true; }
const char *ardop_log_get_directory() { return ""; }
void ardop_log_set_port(const uint16_t p) { (void)p; }
void ardop_log_set_level_console(const int l) { (void)l; }
void ardop_log_set_level_file(const int l) { (void)l; }
int ardop_log_get_level_console() { return ZF_LOG_NONE; }
int ardop_log_get_level_file() { return ZF_LOG_NONE; }
void ardop_log_session_header(const char *r, const time_t d) { (void)r; (void)d; }
void ardop_log_session_footer() {}

int main(int argc, char *argv[])
{
	if (argc > 1 && !strcmp(argv[1], "--version")) { printf("%s %s\n", ProductName, ProductVersion); return 0; }
#ifdef WIN32
	_setmode(_fileno(stdin), _O_BINARY);
	_setmode(_fileno(stdout), _O_BINARY);
#endif
	int laengen[] = {2, 4, 8, 16, 32, 36, 50, 64};
	init_rs(laengen, 8);
	ardopmain();
	return 0;
}
