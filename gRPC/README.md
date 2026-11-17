# SmartPack – gRPC storitev za pakiranje

Samostojna rešitev Naloge 5 prikazuje priporočila za pakiranje iz Naloge 2. Uporablja Python, gRPC, Protocol Buffers in Streamlit. Po namestitvi ne potrebuje internetne povezave ali ključev API.

## Podatki in arhitektura

`Streamlit (app.py) → PackingClient (client.py) → PackingService (server.py) → Parser/data/packing_data.json`

Samo strežnik bere obstoječi Wikivoyage JSON. Parserja ne zaganja samodejno. Podatke znova prebere pri vsakem zahtevku, zato spremembe parserjeve datoteke veljajo pri naslednjem klicu. Neveljavne ali manjkajoče podatke prijavi kot napako; nadomestnih seznamov ni.

| Metoda | Tip | Vhod | Izhod |
| --- | --- | --- | --- |
| `GetCategories` | unary | prazen zahtevek | razpoložljive kategorije |
| `GetItemsByCategory` | unary | kategorija | predmeti iz kategorije |
| `SearchItems` | unary | iskalno besedilo | predmeti z delnim ujemanjem, ne glede na velikost črk |
| `StreamPackingItems` | server streaming | ena ali več kategorij | posamezna sporočila `PackingItem` |

## Namestitev na Windows

Ukazi PowerShell uporabljajo skupno virtualno okolje v korenu projekta; aktivacija ni potrebna. Preverjeno s Python 3.14. Če okolje še ne obstaja, ga ustvarite s `py -m venv .venv` iz `D:\SmartPack`.

```powershell
Set-Location D:\SmartPack\gRPC
& ../.venv/Scripts/python.exe -m pip install -r requirements.txt
```

## Zagon v dveh terminalih

Terminal 1:

```powershell
Set-Location D:\SmartPack\gRPC
& ../.venv/Scripts/python.exe server.py
```

Terminal 2:

```powershell
Set-Location D:\SmartPack\gRPC
& ../.venv/Scripts/python.exe -m streamlit run app.py
```

Odprite naslov, ki ga izpiše Streamlit (običajno `http://localhost:8501`). Izberite kategorijo, poiščite predmet ali izberite več kategorij in kliknite **Začni pretakanje**. Predmeti in števec se osvežijo ob vsakem prejetem sporočilu. Nov zagon pretakanja zamenja prejšnje rezultate; običajna sprememba drugih polj jih ohrani.

Za vidno demonstracijo strežnik namesto običajnega ukaza zaženite z:

```powershell
& ../.venv/Scripts/python.exe server.py --demo-delay 0.15
```

Razmik je na strežniku in ni potreben za delovanje streaminga. Privzeti naslov je `127.0.0.1:50051`. Za povezavo aplikacije z drugim, že zagnanim primerkom servisa nastavite `$env:SMARTPACK_GRPC_TARGET='127.0.0.1:50052'` pred zagonom Streamlita (uporabno tudi za testiranje). Če strežnik ni dosegljiv, ga zaženite in kliknite **Ponovno poveži**. Oba procesa ustavite s Ctrl+C.

## Generiranje protobuf kode

Generirani datoteki sta že vključeni. Po spremembi `packing.proto` ju znova ustvarite iz mape `gRPC`:

```powershell
& ../.venv/Scripts/python.exe -m grpc_tools.protoc -I. --python_out=. --grpc_python_out=. packing.proto
```

## Testiranje

```powershell
Set-Location D:\SmartPack\gRPC
& ../.venv/Scripts/python.exe -m unittest discover -s tests -v
& ../.venv/Scripts/python.exe -m compileall -q .
& ../.venv/Scripts/python.exe -m pip check
```

Testi uporabljajo začasne podatke in prave lokalne gRPC povezave na prostih vratih. Preverijo tudi delno dostavo streama, odpoved, AppTest interakcije, sprotno posodobitev števca, ohranjanje rezultatov in ponovno povezavo.

## Omejitve

To je lokalni demonstracijski servis brez prijave in TLS. Uporablja obstoječe angleške nazive iz parserja; vmesnik je slovenski. Unary klici imajo 5-sekundno, celoten stream pa 60-sekundno časovno omejitev. Ob prekinitvi streama ostanejo prej prejeti predmeti vidni, zaključek pa se ne izpiše kot uspešen. Potrebna je veljavna lokalna datoteka parserja.
