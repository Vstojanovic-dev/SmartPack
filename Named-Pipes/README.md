# SmartPack – Analiza teže prtljage

Naloga 7 pri predmetu Tehnologije integracije in digitalizacije prikazuje komunikacijo med dvema procesoma prek poimenovane cevi Windows. V aplikaciji izberete nahrbtnik, kabinski kovček ali veliki kovček, prilagodite omejitev in težo prazne prtljage ter uredite seznam predmetov. Strežnik izračuna skupno težo, preostanek ali prekoračitev, izkoristek dovoljene teže in porazdelitev teže po kategorijah.

## Arhitektura

```text
Streamlit → odjemalec → poimenovana cev → strežnik Python
Streamlit ← odjemalec ← poimenovana cev ← strežnik Python
```

Strežnik prek `pywin32` odpre lokalno dvosmerno cev `\\.\pipe\smartpack_luggage_analyzer`. Odjemalec za vsako analizo odpre novo povezavo. V bajtnem načinu štiribajtna glava v zapisu little-endian določa dolžino sporočila JSON v bajtih. Sporočila uporabljajo UTF-8, branje poteka po delih, največja dovoljena velikost sporočila pa je 256 KiB. Identifikator `request_id` povezuje odgovor z zahtevkom. Izračuni potekajo v celih gramih na strežniku, aplikacija pa prejete teže prikaže v kilogramih.

## Namestitev in zagon

Potrebujete Windows 10 ali 11 in Python 3.11 ali novejši. Spodnji ukazi uporabijo navidezno okolje SmartPack ali ga po potrebi ustvarijo.

```powershell
Set-Location 'D:\SmartPack\Named-Pipes'
if (-not (Test-Path '..\.venv\Scripts\python.exe')) { python -m venv '..\.venv' }
..\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

V prvem terminalu iz iste mape zaženite strežnik.

```powershell
..\.venv\Scripts\python.exe pipe_server.py
```

V drugem terminalu odprite isto mapo in zaženite aplikacijo. Oba procesa zaženite pod istim uporabniškim računom Windows. Odprite naslov, ki ga izpiše Streamlit.

```powershell
..\.venv\Scripts\python.exe -m streamlit run app.py
```

## Primer sporočil

Primer prikazuje kabinski kovček s tremi vrsticami predmetov.

```json
{
  "request_id": "1e242ba7-b697-4706-aaba-fd07a9d1b4bb",
  "action": "analyze_luggage",
  "luggage": {"type": "Kabinski kovček", "empty_weight_g": 2500, "max_weight_g": 10000},
  "items": [
    {"name": "Majica", "category": "Oblačila", "quantity": 2, "unit_weight_g": 180},
    {"name": "Kavbojke", "category": "Oblačila", "quantity": 1, "unit_weight_g": 650},
    {"name": "Prenosnik", "category": "Elektronika", "quantity": 1, "unit_weight_g": 1500}
  ]
}
```

```json
{
  "request_id": "1e242ba7-b697-4706-aaba-fd07a9d1b4bb",
  "success": true,
  "data": {
    "total_items_quantity": 4,
    "items_weight_g": 2510,
    "empty_luggage_weight_g": 2500,
    "total_weight_g": 5010,
    "max_weight_g": 10000,
    "remaining_weight_g": 4990,
    "overweight_g": 0,
    "utilization_percent": 50.1,
    "is_overweight": false,
    "category_weights": [
      {"category": "Oblačila", "weight_g": 1010},
      {"category": "Elektronika", "weight_g": 1500}
    ],
    "heaviest_item": {"name": "Prenosnik", "quantity": 1, "weight_g": 1500},
    "heaviest_category": {"category": "Elektronika", "weight_g": 1500}
  },
  "error": null
}
```

## Obravnava napak

Privzeta časovna omejitev odjemalca je tri sekunde za povezovanje, pošiljanje in sprejem celotnega odgovora. Če strežnik ni dosegljiv, se ne odzove pravočasno ali se povezava prekine, aplikacija prikaže sporočilo in ohrani vnesene podatke. Strežnik pri neveljavnem vnosu vrne strukturirano napako. Po zagonu strežnika znova kliknite **Analiziraj prtljago**. Sprememba vnosa zahteva novo analizo.

## Preverjanje

```powershell
..\.venv\Scripts\python.exe -m compileall -q .
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Integracijski testi zaženejo ločen strežniški proces in uporabljajo enolična imena cevi. Za ročni preizkus uredite seznam, analizirajte prtljago, ustavite strežnik s `Ctrl+C` ter ponovite analizo. Po ponovnem zagonu strežnika pošljite isti vnos iz odprte aplikacije.

## Omejitve

Privzete teže so okvirne in jih lahko prilagodite svojim potrebam. Za potovanje uporabite omejitev iz svoje rezervacije. Izračun temelji na vnesenih vrednostih. Dejansko težo prtljage potrdite s tehtanjem.
