una versione del modello Moss Image ricreata in flux 2 , con lora pss torte, adattata in flux 2 ,con delle images di esempio, nel file bndg;
CLONE REPO: git clone: https://github.com/asprho-arkimete/replica_Moss_Images_in_Flux2.git
cd replica_Moss_Images_in_Flux2
create ambiente virtuale: python 3.10 -m venv vf2
istalla cuda dal sito ufficiale: https://pytorch.org/get-started/locally/ 
istall requisiti: pip install -r requirements.txt
crea cartelle:
makedir '.\loraflux2'
makedirs '.\output'
scarica il rar: lora flux 2: hugginface_download : Asprho/megalora
scarica lora 2 bndg: huggin_face_download: 'Asprho/bndg'
scarica il rar bndg e disizzipalo e mettilo nella cartella loraflux2    
disizzippa i files rar e metti tutte le lora scaricate da hugging face nei due link nella cartella loraflux2
disizzima file images moss.7z
avvia file : python flux23d.py
buon editing pss torte 
