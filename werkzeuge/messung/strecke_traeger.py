#!/usr/bin/env python3
"""Kabelstrecke zwischen zwei HackRF prüfen: Träger in beide Richtungen, Abstand zum Rauschen im FFT-Bin
(65536 Punkte bei 2 MS/s, ≈ 30 Hz). Zum Vergleich vor Live-Tests; NUR ÜBER KABEL MIT DÄMPFUNG, TX-VGA 0.
Frequenz und Seriennummern im Skript anpassen."""
import time, threading, numpy as np
from hamtoolbox import geraete
from hamtoolbox.geraete import sicherheit
A="hackrf:0000000000000000d63861dc2e517453"; B="hackrf:0000000000000000436c63dc2f566163"
f=3_604_000.0
def messen(txk, rxk):
    rx = geraete.erzeuge(rxk, 0.0, {"lna": 16, "vga": 20}); tx = geraete.erzeuge(txk, 0.0, {"txvga": 0})
    werte=[]
    def blk(b):
        x=b.samples; sp=np.abs(np.fft.fft(x[:65536]))**2; fr=np.fft.fftfreq(65536, 1/b.rate)
        i=np.argmin(np.abs(fr-(f-mitte_rx))); werte.append(10*np.log10(sp[max(0,i-3):i+4].max()/np.median(sp)+1e-12))
    mitte_rx = f - 300_000
    rx.starte_empfang(mitte_rx, 2_000_000.0, blk); time.sleep(1.5); ruhe=np.median(werte[-10:])
    mitte_tx = f + 100_000
    q=lambda n: (0.5*np.exp(2j*np.pi*(f-mitte_tx)/2e6*(np.arange(n)+q.k))).astype(np.complex64)
    q.k=0
    def quelle(n):
        y=q(n); q.k+=n; return y
    tx.starte_senden(mitte_tx, 2_000_000.0, quelle, belegt_hz=(f-1000, f+1000), kabeltest=True); time.sleep(1.5)
    traeger=np.median(werte[-10:]); tx.stoppe_senden(); rx.stoppe_empfang(); rx.schliessen(); tx.schliessen()
    print(f"{txk[-8:]} → {rxk[-8:]}: Träger {traeger:.1f} dB über Rauschen (ohne: {ruhe:.1f} dB)")
messen(A, B); messen(B, A)
