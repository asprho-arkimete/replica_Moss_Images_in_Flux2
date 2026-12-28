#!/usr/bin/env python3
"""Interfaccia grafica per cercavideo.py (deve stare nella stessa cartella).

Installa:  pip install tkinterdnd2 pillow
Avvia:     python interfaccia.py
"""
import json
import os
import queue
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageOps, ImageTk
from tkinterdnd2 import DND_FILES, TkinterDnD

FILE_STATO = Path(__file__).with_name("ultimo.json")  # ultima foto e descrizione
BLOCCO = 8            # pagine valutate in una sola chiamata
ESTENSIONI = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def valuta_blocco(cv, descrizione, soggetto, pagine):
    """Valuta piu' pagine con una sola chiamata al modello."""
    elenco = "\n".join(
        f"{n}. {str(p.get('title'))[:100]} | {str(p.get('snippet') or '')[:120]}"
        for n, p in enumerate(pagine, 1))
    try:
        dati = cv.chiedi(
            f"Soggetto cercato: {soggetto}. Richiesta: {descrizione}.\n"
            f"Risultati:\n{elenco}\n"
            "Dai a ogni risultato un voto di coerenza da 0 a 10 e un motivo "
            "di massimo 5 parole. Rispondi solo in JSON: "
            '{"voti": [{"n": 1, "voto": 7, "motivo": "..."}]}',
            [])
        voti = {int(v["n"]): v for v in dati["voti"]}
        return [(float(voti[n]["voto"]), p, voti[n].get("motivo", ""))
                for n, p in enumerate(pagine, 1)]
    except Exception as e:
        # risposta incompleta o non leggibile: valuta una pagina alla volta
        print(f"Blocco non leggibile ({e}), valuto singolarmente")
        risultati = []
        for p in pagine:
            try:
                voto, motivo = cv.valuta(descrizione, soggetto, p)
                risultati.append((voto, p, motivo))
            except Exception as errore:
                print(f"Salto {p['link']}: {errore}")
        return risultati


class App:
    def __init__(self, root):
        self.root = root
        self.percorso = ""      # path dell'immagine scelta
        self.immagine = None    # immagine originale (PIL)
        self.foto_tk = None     # riferimento necessario a Tkinter
        self.coda = queue.Queue()
        self.occupato = False

        root.title("Cerca video da una foto")
        root.geometry("1100x700")
        root.minsize(800, 550)
        root.columnconfigure(0, weight=1, uniform="col")
        root.columnconfigure(1, weight=1, uniform="col")
        root.rowconfigure(0, weight=1)

        # --- colonna sinistra: immagine e descrizione ---
        sx = ttk.Frame(root, padding=10)
        sx.grid(row=0, column=0, sticky="nsew")
        sx.columnconfigure(0, weight=1)
        sx.rowconfigure(0, weight=1)

        self.canvas = tk.Canvas(sx, bg="#2b2b2b", highlightthickness=0, cursor="hand2")
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.canvas.drop_target_register(DND_FILES)
        self.canvas.dnd_bind("<<Drop>>", self.al_rilascio)
        self.canvas.bind("<Button-1>", lambda e: self.sfoglia())
        self.canvas.bind("<Configure>", lambda e: self.disegna())

        self.etichetta_path = ttk.Label(sx, text="Nessuna immagine", wraplength=500)
        self.etichetta_path.grid(row=1, column=0, sticky="w", pady=(5, 10))

        ttk.Label(sx, text="Descrizione della ricerca:").grid(row=2, column=0, sticky="w")
        self.testo = tk.Text(sx, height=4, wrap="word", undo=True)
        self.testo.grid(row=3, column=0, sticky="ew")

        self.solo_video = tk.BooleanVar(value=True)
        ttk.Checkbutton(sx, text="Solo video", variable=self.solo_video).grid(
            row=4, column=0, sticky="w", pady=5)
        self.con_voti = tk.BooleanVar(value=False)
        ttk.Checkbutton(sx, text="Ordina con il modello (lento)",
                        variable=self.con_voti).grid(row=4, column=0, sticky="e", pady=5)

        self.pulsante = ttk.Button(sx, text="Avvia ricerca", command=self.avvia)
        self.pulsante.grid(row=5, column=0, sticky="ew", ipady=6)

        # --- colonna destra: risultati ---
        dx = ttk.Frame(root, padding=10)
        dx.grid(row=0, column=1, sticky="nsew")
        dx.columnconfigure(0, weight=1)
        dx.rowconfigure(1, weight=1)

        ttk.Label(dx, text="Risultati (clicca un link per aprirlo):").grid(
            row=0, column=0, sticky="w")
        self.risultati = tk.Text(dx, wrap="word", state="disabled", padx=8, pady=8)
        self.risultati.grid(row=1, column=0, sticky="nsew")
        barra = ttk.Scrollbar(dx, command=self.risultati.yview)
        barra.grid(row=1, column=1, sticky="ns")
        self.risultati.config(yscrollcommand=barra.set)

        self.avanzamento = ttk.Progressbar(dx, mode="indeterminate")
        self.avanzamento.grid(row=2, column=0, sticky="ew", pady=5)
        self.stato = ttk.Label(dx, text="Pronto")
        self.stato.grid(row=3, column=0, sticky="w")

        self.ripristina()
        self.root.after(100, self.leggi_coda)

    # ---------- immagine ----------
    def al_rilascio(self, evento):
        file = self.root.tk.splitlist(evento.data)  # gestisce spazi nei nomi
        if file:
            self.carica_immagine(file[0])
        return evento.action

    def sfoglia(self):
        scelto = filedialog.askopenfilename(
            filetypes=[("Immagini", "*.png *.jpg *.jpeg *.webp *.bmp")])
        if scelto:
            self.carica_immagine(scelto)

    def carica_immagine(self, percorso, avvisa=True):
        try:
            if Path(percorso).suffix.lower() not in ESTENSIONI:
                raise ValueError("formato non supportato")
            with Image.open(percorso) as img:
                self.immagine = ImageOps.exif_transpose(img).convert("RGB")
        except Exception as e:
            if avvisa:
                messagebox.showerror("Immagine non valida", f"{percorso}\n{e}")
            return
        self.percorso = os.path.abspath(percorso)
        self.etichetta_path.config(text=self.percorso)
        self.disegna()
        self.salva()

    def disegna(self):
        larghezza, altezza = self.canvas.winfo_width(), self.canvas.winfo_height()
        if larghezza < 10 or altezza < 10:
            return
        self.canvas.delete("all")
        if self.immagine is None:
            self.canvas.create_text(
                larghezza // 2, altezza // 2, fill="#bbbbbb", justify="center",
                text="Trascina qui un'immagine\n(oppure clicca)")
            return
        # ridimensiona mantenendo le proporzioni
        copia = ImageOps.contain(self.immagine, (larghezza, altezza))
        self.foto_tk = ImageTk.PhotoImage(copia)
        self.canvas.create_image(larghezza // 2, altezza // 2, image=self.foto_tk)

    # ---------- salvataggio ----------
    def salva(self):
        dati = {"immagine": self.percorso,
                "descrizione": self.testo.get("1.0", "end").strip()}
        try:
            FILE_STATO.write_text(json.dumps(dati, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def ripristina(self):
        try:
            dati = json.loads(FILE_STATO.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        self.testo.insert("1.0", dati.get("descrizione", ""))
        if os.path.isfile(dati.get("immagine", "")):
            self.carica_immagine(dati["immagine"], avvisa=False)

    # ---------- ricerca ----------
    def avvia(self):
        if self.occupato:
            return
        descrizione = self.testo.get("1.0", "end").strip()
        if not self.percorso or not os.path.isfile(self.percorso):
            messagebox.showwarning("Manca l'immagine", "Trascina o scegli un'immagine.")
            return
        if not descrizione:
            messagebox.showwarning("Manca il testo", "Scrivi la descrizione della ricerca.")
            return

        self.salva()
        self.occupato = True
        self.pulsante.config(state="disabled")
        self.risultati.config(state="normal")
        self.risultati.delete("1.0", "end")
        self.risultati.config(state="disabled")
        self.avanzamento.start(10)
        threading.Thread(
            target=self.lavora,
            args=(self.percorso, descrizione, self.solo_video.get(),
                  self.con_voti.get()),
            daemon=True,
        ).start()

    def lavora(self, foto, descrizione, solo_video, con_voti):
        """Gira in un thread: parla con la finestra solo tramite la coda."""
        try:
            self.coda.put(("stato", "Avvio..."))
            import cercavideo as cv

            if not os.environ.get("SERPER_API_KEY"):
                raise RuntimeError("Manca la chiave SERPER_API_KEY in cercavideo.py")
            cv.SOLO_VIDEO = solo_video
            if cv.modello is None:
                self.coda.put(("stato", "Carico il modello (solo la prima volta)..."))
                cv.carica_modello()

            self.coda.put(("stato", "Analizzo la foto..."))
            soggetto, ricerche = cv.crea_ricerche(foto, descrizione)
            self.coda.put(("testo", f"Soggetto: {soggetto}\n"
                                    f"Ricerche: {', '.join(ricerche)}\n\n"))

            self.coda.put(("stato", "Cerco su Google..."))
            trovate = {p["link"]: p for q in ricerche for p in cv.cerca(q)}

            pagine = list(trovate.values())
            if not con_voti:
                # link subito, nell'ordine di Google
                self.coda.put(("link", [(None, p, "") for p in pagine]))
                self.coda.put(("stato", f"Finito: {len(pagine)} risultati"))
                return

            valutate = []
            for inizio in range(0, len(pagine), BLOCCO):
                fine = min(inizio + BLOCCO, len(pagine))
                self.coda.put(("stato", f"Valuto {inizio + 1}-{fine} di {len(pagine)}..."))
                valutate += valuta_blocco(cv, descrizione, soggetto, pagine[inizio:fine])

            valutate.sort(key=lambda r: r[0], reverse=True)
            self.coda.put(("link", valutate[:10]))
            self.coda.put(("stato", f"Finito: {len(valutate[:10])} risultati"))
        except Exception as e:
            self.coda.put(("errore", f"{type(e).__name__}: {e}"))
        finally:
            self.coda.put(("fine", None))

    def leggi_coda(self):
        while not self.coda.empty():
            tipo, valore = self.coda.get()
            if tipo == "stato":
                self.stato.config(text=valore)
            elif tipo == "testo":
                self.scrivi(valore)
            elif tipo == "link":
                self.mostra_link(valore)
            elif tipo == "errore":
                self.stato.config(text="Errore")
                messagebox.showerror("Errore", valore)
            elif tipo == "fine":
                self.occupato = False
                self.pulsante.config(state="normal")
                self.avanzamento.stop()
        self.root.after(100, self.leggi_coda)

    def scrivi(self, testo, tag=()):
        self.risultati.config(state="normal")
        self.risultati.insert("end", testo, tag)
        self.risultati.config(state="disabled")

    def mostra_link(self, valutate):
        if not valutate:
            self.scrivi("Nessun risultato.\n")
        for i, (voto, pagina, motivo) in enumerate(valutate):
            link = pagina["link"]
            tag = f"link{i}"
            self.risultati.tag_config(tag, foreground="#0b57d0", underline=True)
            self.risultati.tag_bind(tag, "<Button-1>", lambda e, u=link: self.apri(u))
            self.risultati.tag_bind(
                tag, "<Enter>", lambda e: self.risultati.config(cursor="hand2"))
            self.risultati.tag_bind(
                tag, "<Leave>", lambda e: self.risultati.config(cursor=""))
            punteggio = "" if voto is None else f"[{voto:.0f}/10] "
            self.scrivi(f"{punteggio}{pagina.get('title')}\n")
            self.scrivi(link, tag)
            self.scrivi(f"\n{motivo}\n\n" if motivo else "\n\n")

    def apri(self, link):
        if link.startswith(("http://", "https://")):
            webbrowser.open(link)


if __name__ == "__main__":
    finestra = TkinterDnD.Tk()
    App(finestra)
    finestra.mainloop()