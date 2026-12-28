#!/usr/bin/env python3
"""Da una foto + descrizione cerca su Google le pagine coerenti.

Uso:  python trova_video.py                      (usa FOTO e DESCRIZIONE qui sotto)
      python trova_video.py foto.jpg "descrizione"
Serve: torch, transformers, accelerate, bitsandbytes, pillow
       e la variabile SERPER_API_KEY (serper.dev)
"""
import json
import os
import sys
import urllib.request

import torch
from PIL import Image
from transformers import AutoModelForMultimodalLM, AutoProcessor, BitsAndBytesConfig

MODELLO = "TrevorJS/gemma-4-E4B-it-uncensored"  # scaricato da Hugging Face

# ---- MODIFICA QUI ----
FOTO = "./output/flux2_5.png"
DESCRIZIONE = "un cesto di mollette per il bucato con colorazione azzurra e verde"
SOLO_VIDEO = True  # False = tutte le pagine web
QUATTRO_BIT = True  # meno memoria video; False se hai almeno 20 GB
# ----------------------

# incolla qui la chiave di serper.dev, tra le virgolette
CHIAVE_SERPER = "5da6f1a1a6f58c741f055faadd5ff920416f00a5"
if CHIAVE_SERPER:
    os.environ["SERPER_API_KEY"] = CHIAVE_SERPER


processor = None
modello = None


def carica_modello():
    global processor, modello
    opzioni = {"device_map": "auto", "dtype": torch.bfloat16}
    if QUATTRO_BIT:
        opzioni["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.bfloat16,
            # le parti per immagini e audio restano a precisione piena
            llm_int8_skip_modules=["vision_tower", "embed_vision",
                                   "audio_tower", "embed_audio", "lm_head"],
        )
    processor = AutoProcessor.from_pretrained("google/gemma-4-E4B-it")
    modello = AutoModelForMultimodalLM.from_pretrained(MODELLO, **opzioni)


def chiedi(prompt, immagini):
    contenuto = [{"type": "image", "image": Image.open(f).convert("RGB")}
                 for f in immagini]
    contenuto.append({"type": "text", "text": prompt})
    ingressi = processor.apply_chat_template(
        [{"role": "user", "content": contenuto}],
        tokenize=True, return_dict=True, return_tensors="pt",
        add_generation_prompt=True, enable_thinking=False,
    ).to(modello.device)
    with torch.inference_mode():
        uscita = modello.generate(**ingressi, max_new_tokens=400, do_sample=False)
    testo = processor.decode(
        uscita[0][ingressi["input_ids"].shape[-1]:], skip_special_tokens=True
    )
    # prende solo il blocco JSON, anche se c'e' altro testo intorno
    return json.loads(testo[testo.find("{"):testo.rfind("}") + 1])


def crea_ricerche(foto, descrizione):
    dati = chiedi(
        "Guarda la foto e descrivi il soggetto, i colori e lo stile. "
        f"Descrizione dell'utente: {descrizione}. "
        "Scrivi 3 ricerche Google brevi e generiche per trovare contenuti "
        "con soggetto e stile simili. "
        'Rispondi in JSON: {"prodotto": "soggetto, colori e stile", '
        '"ricerche": ["...", "...", "..."]}',
        [foto],
    )
    return dati["prodotto"], dati["ricerche"][:3]


def cerca(query, n=10):
    tipo = "videos" if SOLO_VIDEO else "search"
    richiesta = urllib.request.Request(
        f"https://google.serper.dev/{tipo}",
        data=json.dumps({"q": query, "gl": "it", "hl": "it", "num": n}).encode(),
        headers={"X-API-KEY": os.environ["SERPER_API_KEY"],
                 "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(richiesta, timeout=30) as r:
        return json.load(r).get("videos" if SOLO_VIDEO else "organic", [])


def valuta(descrizione, prodotto, pagina):
    dati = chiedi(
        f"Soggetto cercato: {prodotto}. Richiesta: {descrizione}. "
        f"Titolo della pagina: {pagina.get('title')}. "
        f"Estratto: {pagina.get('snippet')}. Indirizzo: {pagina.get('link')}. "
        'Quanto è coerente la pagina? JSON: {"voto": 0-10, "motivo": "breve"}',
        [],
    )
    return float(dati["voto"]), dati.get("motivo", "")


def main():
    if not os.environ.get("SERPER_API_KEY"):
        sys.exit("Manca la variabile SERPER_API_KEY.")

    foto = sys.argv[1] if len(sys.argv) > 1 else FOTO
    descrizione = sys.argv[2] if len(sys.argv) > 2 else DESCRIZIONE
    if not os.path.isfile(foto):
        sys.exit(f"Foto non trovata: {os.path.abspath(foto)}")

    carica_modello()
    prodotto, ricerche = crea_ricerche(foto, descrizione)
    print(f"Soggetto riconosciuto: {prodotto}\nRicerche: {ricerche}\n")

    trovate = {p["link"]: p for q in ricerche for p in cerca(q)}
    risultati = []
    for pagina in trovate.values():
        try:
            voto, motivo = valuta(descrizione, prodotto, pagina)
        except Exception as e:
            print(f"Salto {pagina['link']}: {e}")
            continue
        risultati.append((voto, pagina, motivo))

    for voto, pagina, motivo in sorted(risultati, key=lambda r: r[0], reverse=True)[:10]:
        print(f"[{voto:.0f}/10] {pagina.get('title')}\n"
              f"  {pagina['link']}\n  {motivo}\n")


if __name__ == "__main__":
    main()
