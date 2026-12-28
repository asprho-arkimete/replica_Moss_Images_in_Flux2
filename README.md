# Replica di Moss Image in FLUX.2

Una versione del modello Moss Image ricreata in FLUX.2 [klein] 9B, con LoRA "PSS torte" adattate a FLUX.2. Le immagini di esempio sono nel file `bndg`.

## Funzioni

- **Generazione ed editing** con fino a 4 immagini di riferimento (trascinamento nella finestra)
- **Fino a 2 LoRA**, ciascuna con la propria scala
- **Prompt in italiano**, tradotto automaticamente in inglese prima della generazione
- **Ricerca**: da una foto e una descrizione trova video o pagine simili su Google

## Requisiti

- Windows con GPU NVIDIA e driver compatibile con CUDA 13.2
- Python 3.10
- Git
- Un account Hugging Face

## Installazione

I comandi sono per PowerShell.

1. Clona il repository:

   ```powershell
   git clone https://github.com/asprho-arkimete/replica_Moss_Images_in_Flux2.git
   cd replica_Moss_Images_in_Flux2
   ```

2. Crea e attiva l'ambiente virtuale:

   ```powershell
   py -3.10 -m venv vf2
   .\vf2\Scripts\Activate.ps1
   ```

3. Installa le dipendenze (PyTorch con CUDA è già incluso):

   ```powershell
   pip install -r requirements.txt
   ```

4. Accetta la licenza del modello sulla pagina di [FLUX.2-klein-9B](https://huggingface.co/black-forest-labs/FLUX.2-klein-9B), poi accedi con il tuo token:

   ```powershell
   hf auth login
   ```

## LoRA

1. Crea le cartelle:

   ```powershell
   mkdir loraflux2, output
   ```

2. Scarica i file RAR da Hugging Face:

   ```powershell
   hf download Asprho/megalora --local-dir downloads\megalora
   hf download Asprho/bndg --local-dir downloads\bndg
   ```

3. Estrai gli archivi e copia tutti i file `.safetensors` direttamente in `loraflux2` (le sottocartelle non vengono lette).

4. estrai anche archivio: images moss.7z, per imagini di riferimento PSS TORTE

## Avvio

```powershell
python flux23d.py
```

Il primo avvio di una generazione scarica il modello, quindi richiede tempo e diversi GB di spazio su disco.

1. Trascina le immagini nei riquadri colorati (facoltativo).
2. Scegli steps, risoluzione e LoRA. Le opzioni `1024x*`, `1080x*` e `1920x*` mantengono le proporzioni della prima immagine.
3. Scrivi il prompt e premi **Genera**.

Le immagini vengono salvate in `output`. La finestra può non rispondere durante la generazione.

## Ricerca (facoltativa)

Serve una chiave API di [serper.dev](https://serper.dev). Impostala prima di avviare il programma:

```powershell
$env:SERPER_API_KEY = "la-tua-chiave"
python flux23d.py
```

Poi premi **Ricerca**. Al primo utilizzo viene scaricato il modello Gemma 4. La finestra di ricerca usa memoria video insieme a FLUX: se la memoria non basta, chiudi il generatore e avvia solo `python interfaccia.py`.

Buon editing delle PSS torte!
