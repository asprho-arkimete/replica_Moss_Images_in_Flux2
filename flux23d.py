import os
import tkinter as tk
from tkinter import ttk
import token

import torch
from diffusers import Flux2KleinPipeline
from optimum.quanto import freeze, qfloat8, quantize
from PIL import Image, ImageTk, ImageOps
from tkinterdnd2 import TkinterDnD, DND_FILES

 

import gc

pipe = None          # modello tenuto in memoria tra una generazione e l'altra
lora_usate = None    # lora e scale dell'ultimo caricamento

def flux2():
    global pipe, lora_usate

    def resize_image(path, target_dim):
        img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        w, h = img.size
        rw, rh = target_dim, target_dim
        if w >= h:
            rh = (target_dim * h) // w
        else:
            rw = (target_dim * w) // h
        return img.resize((rw, rh), Image.Resampling.BICUBIC)

    # lora scelte adesso (per "nessuna" la scala non conta)
    lora_attuali = tuple(
        (combo.get(), None if combo.get() == "nessuna" else float(scala.get()))
        for combo, scala in ((lora1, scala1), (lora2, scala2))
    )

    # carico il modello solo la prima volta o se sono cambiate le lora
    if pipe is None or lora_attuali != lora_usate:
        # libero il vecchio modello prima di caricare il nuovo
        pipe = None
        lora_usate = None
        gc.collect()
        torch.cuda.empty_cache()

        nuovo = Flux2KleinPipeline.from_pretrained(
            "black-forest-labs/FLUX.2-klein-9B", dtype=torch.bfloat16)

        # LoRA
        nomi, pesi = [], []
        for nome, (file_lora, peso) in zip(("lora1", "lora2"), lora_attuali):
            if file_lora == "nessuna":
                print(f"nessuna {nome}")
                continue
            nuovo.load_lora_weights(dir_loras, weight_name=file_lora, adapter_name=nome)
            nomi.append(nome)
            pesi.append(peso)
        if nomi:
            nuovo.set_adapters(nomi, adapter_weights=pesi)
            nuovo.fuse_lora(adapter_names=nomi)
            nuovo.unload_lora_weights()

        print("Quantizzo il modello")
        quantize(nuovo.transformer, weights=qfloat8)
        freeze(nuovo.transformer)
        quantize(nuovo.text_encoder, weights=qfloat8, exclude="lm_head")
        freeze(nuovo.text_encoder)
        print("Modello quantizzato")

        # salvo solo se il caricamento è andato a buon fine
        pipe = nuovo
        lora_usate = lora_attuali
    else:
        print("Stesse lora: uso il modello già caricato")

    # tolgo l'offload della generazione precedente prima di tradurre
    pipe.remove_all_hooks()

    # traduzione ita -> eng con il text encoder (Qwen3)
    messaggi = [
        {"role": "system", "content": "Translate the user's text from Italian to English. "
                                      "Reply only with the translation."},
        {"role": "user", "content": text.get("1.0", "end").strip()},
    ]
    chat = pipe.tokenizer.apply_chat_template(
        messaggi, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    pipe.text_encoder.to("cuda")
    inputs = pipe.tokenizer(chat, return_tensors="pt").to("cuda")
    with torch.no_grad():
        out = pipe.text_encoder.generate(**inputs, max_new_tokens=300, do_sample=False)
    prompt = pipe.tokenizer.decode(
        out[0][inputs.input_ids.shape[1]:], skip_special_tokens=True).strip()
    print(f"Prompt tradotto: {prompt}")
    pipe.text_encoder.to("cpu")
    torch.cuda.empty_cache()

    # va attivato dopo la traduzione
    pipe.enable_model_cpu_offload()

    # immagini di riferimento
    images = []
    for p in paths_images:
        if p is not None and os.path.exists(p):
            images.append(resize_image(p, 512))

    # risoluzione di output
    if paths_images[0] is not None and os.path.exists(paths_images[0]):
        if "*" in risoluzione.get():
            max = int(risoluzione.get().split('x')[0])
            wg, hg = resize_image(paths_images[0], max).size
        else:
            wg, hg = risoluzione.get().split('x')
    else:
        wg, hg = risoluzione.get().split('x')
        if "*" in hg:   # senza immagine diventa quadrata
            hg = wg

    image = pipe(
        prompt=prompt,
        image=images or None,
        width=int(wg),
        height=int(hg),
        guidance_scale=1.0,
        num_inference_steps=int(steps.get()),
        generator=torch.Generator(device="cpu").manual_seed(0),
    ).images[0]

    # salvataggio (a piena risoluzione)
    os.makedirs("output", exist_ok=True)
    k = 0
    while os.path.exists(f"output/flux2_{k}.png"):
        k += 1
    image.save(f"output/flux2_{k}.png")

    # ridimensiona SOLO l'anteprima e la mette nel riquadro rosso
    anteprima = ImageOps.contain(image, (dim1, dim1), Image.Resampling.LANCZOS)
    frame.delete("all")
    frame.image = ImageTk.PhotoImage(anteprima)
    frame.create_image(dim1 // 2, dim1 // 2, image=frame.image)

# ---------------------------------------------------------------- interfaccia
window = TkinterDnD.Tk()
window.title("flux 2 3d")
window.geometry("1024x900")
window.resizable(False, False)

# --- Immagine principale ---
dim1 = 512
frame_1 = tk.Frame(window)
frame_1.grid(row=0, column=0, sticky="nw")
frame = tk.Canvas(frame_1, width=dim1, height=dim1, bg="red", highlightthickness=0)
frame.grid(row=0, column=0)

# --- Immagini di riferimento ---
dim2 = 128
frame_2 = tk.Frame(window)
frame_2.grid(row=0, column=1, sticky="nw")
paths_images = [None] * 4
refs = []
colori = ["pink", "blue", "green", "orange"]


def drag_drop(event, i):
    path = window.tk.splitlist(event.data)[0]
    img = ImageOps.exif_transpose(Image.open(path))
    img = ImageOps.contain(img, (dim2, dim2), Image.Resampling.BICUBIC)
    refs[i].delete("all")
    refs[i].image = ImageTk.PhotoImage(img)
    refs[i].create_image(dim2 // 2, dim2 // 2, image=refs[i].image)
    paths_images[i] = path


for i, colore in enumerate(colori):
    riga, colonna = divmod(i, 2)
    ref = tk.Canvas(frame_2, width=dim2, height=dim2, bg=colore, highlightthickness=0)
    ref.grid(row=riga, column=colonna, sticky="nw")
    ref.create_text((dim2 // 2, dim2 // 2), text=f"Inserisci ref {i + 1}")
    ref.drop_target_register(DND_FILES)
    ref.dnd_bind("<<Drop>>", lambda event, i=i: drag_drop(event, i))
    refs.append(ref)

# --- Controlli ---
frame_3 = tk.Frame(window)
frame_3.grid(row=1, column=0, columnspan=2, sticky="nw")

lab_steps = tk.Label(frame_3, text="Steps 8")
lab_steps.grid(row=0, column=0, sticky="nw", padx=5)
steps = tk.Scale(frame_3, from_=1, to=50, resolution=1,
                 orient="horizontal", length=200, showvalue=False,
                 command=lambda v: lab_steps.config(text=f"Steps {v}"))
steps.set(8)
steps.grid(row=1, column=0, sticky="nw", padx=5)

lab_risoluzione = tk.Label(frame_3, text="Risoluzione")
lab_risoluzione.grid(row=0, column=1, sticky="nw", padx=5)
risoluzione = ttk.Combobox(frame_3, state="readonly", width=12, values=[
    "1024x*", "1080x*", "1920x*", "1024x1024", "1024x576",
    "576x1024", "1920x1080", "1080x1080", "1080x1920"])
risoluzione.set("1024x1024")
risoluzione.grid(row=1, column=1, sticky="nw", padx=5)

dir_loras = os.path.join(os.path.dirname(os.path.abspath(__file__)), "loraflux2")
lista_loras = ["nessuna"]
if os.path.isdir(dir_loras):
    lista_loras += sorted(f for f in os.listdir(dir_loras) if f.endswith(".safetensors"))

# lora1
tk.Label(frame_3, text="lora1").grid(row=0, column=2, sticky="nw", padx=5)
lora1 = ttk.Combobox(frame_3, values=lista_loras, state="readonly", width=30)
lora1.set("nessuna")
lora1.grid(row=1, column=2, sticky="nw", padx=5)
lab_scala1 = tk.Label(frame_3, text="scala 1.0")
lab_scala1.grid(row=2, column=2, sticky="nw", padx=5)
scala1 = tk.Scale(frame_3, from_=0.1, to=1.0, resolution=0.1,
                  orient="horizontal", length=200, showvalue=False,
                  command=lambda v: lab_scala1.config(text=f"scala {float(v):.1f}"))
scala1.set(1.0)
scala1.grid(row=3, column=2, sticky="nw", padx=5)

# lora2
tk.Label(frame_3, text="lora2").grid(row=0, column=3, sticky="nw", padx=5)
lora2 = ttk.Combobox(frame_3, values=lista_loras, state="readonly", width=30)
lora2.set("nessuna")
lora2.grid(row=1, column=3, sticky="nw", padx=5)
lab_scala2 = tk.Label(frame_3, text="scala 0.8")
lab_scala2.grid(row=2, column=3, sticky="nw", padx=5)
scala2 = tk.Scale(frame_3, from_=0.1, to=1.0, resolution=0.1,
                  orient="horizontal", length=200, showvalue=False,
                  command=lambda v: lab_scala2.config(text=f"scala {float(v):.1f}"))
scala2.set(0.8)
scala2.grid(row=3, column=3, sticky="nw", padx=5)

# --- Prompt e pulsante ---
frame_4 = tk.Frame(window)
frame_4.grid(row=2, column=0, columnspan=2, sticky="nw", padx=10, pady=5)
text = tk.Text(frame_4, width=70, height=8)
text.grid(row=0, column=0, sticky="nw")

genera = tk.Button(frame_4, text="Genera", width=12, bg="light green", command=flux2)
genera.grid(row=0, column=1, sticky="nw", padx=(10, 0))

#button_ricerca
import subprocess
import sys
from pathlib import Path
processo_ricerca = None

def apri_ricerca():
    global processo_ricerca
    # non apre una seconda finestra se è già aperta
    if processo_ricerca is not None and processo_ricerca.poll() is None:
        return
    script = Path(__file__).resolve().with_name("interfaccia.py")
    processo_ricerca = subprocess.Popen([sys.executable, str(script)], cwd=script.parent)

ricerca = tk.Button(frame_4, text="Ricerca", width=12, bg="light blue", command=apri_ricerca)
ricerca.grid(row=0, column=2, sticky="nw", padx=(10, 0))

window.columnconfigure(1, weight=1)
window.mainloop()