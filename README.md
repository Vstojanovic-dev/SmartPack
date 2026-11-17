# SmartPack – skupni portal

Vseh pet vaj je dosegljivih v eni aplikaciji: XML/JSON potovanja, Wikivoyage parser, odprti podatki SURS, AI pakiranje in gRPC pakiranje. Izberite povezavo na domači strani ali stran v stranskem meniju.

## Zagon v Windows

Dvokliknite `start.bat` iz poljubne mape. Ob prvem zagonu ustvari `.venv` in po potrebi namesti skupne odvisnosti. Zažene gRPC na `127.0.0.1:50051` (obstoječ pripravljen strežnik ponovno uporabi) ter skupni portal v brskalniku. Ustavite procesa s Ctrl+C v njunih oknih.

Ročni zagon iz korena projekta v dveh terminalih:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe gRPC\server.py --demo-delay 0.15
.venv\Scripts\python.exe -m streamlit run app.py
```

Za drug strežnik pri ročnem zagonu nastavite `SMARTPACK_GRPC_TARGET`. Izvirne aplikacije v mapah vaj ostanejo samostojno uporabne.

## Podatki in povezave

- XML/JSON uporablja lokalne datoteke. Prenosa vsebujeta trenutni filtrirani rezultat in ne spreminjata izvirnih izvozov.
- Parser najprej pokaže shranjeni vir. Gumb **Osveži iz Wikivoyage** preveri robots.txt, prenese HTML in atomarno shrani rezultat; napaka ohrani prejšnjo datoteko. Potreben je vaš kontakt (e-pošta ali URL `https://`); možen je tudi `SMARTPACK_CONTACT`.
- Odprti podatki ob odprtju prenesejo SURS PC-Axis; predpomnilnik velja eno uro. Podprti so filtri, grafikoni in primerjava občin.
- AI potrebuje `GEMINI_API_KEY` in `GEOAPIFY_API_KEY`. Prednost imajo okoljske spremenljivke, nato korenski `.streamlit/secrets.toml`, nato obstoječi `LLM/.streamlit/secrets.toml`. Datotek s ključi ne dodajajte v Git. Geoapify določi lokacijo, Open-Meteo z ločenim dejanskim API klicem pridobi vreme, Gemini nato pripravi seznam na podlagi teh podatkov in lokalnega vira Wikivoyage. Nedosegljivo vreme je jasno označeno.
- gRPC stran uporablja izključno `PackingClient` in dejanski ločeni strežnik, ki bere parserjev JSON. Omogoča kategorije, iskanje ter strežniško pretakanje.

Domača stran ne kliče zunanjih storitev. Ob izpadu storitev se prikažejo razumljive napake; aplikacija ne prikazuje izmišljenih rezultatov.

## Preverjanje

```powershell
$env:PYTHONUTF8='1'
.venv\Scripts\python.exe -m unittest discover -s tests -v
.venv\Scripts\python.exe -m pip check
```

Integracijski testi uporabljajo Streamlit AppTest, dejanski začasni gRPC strežnik, začasne parserjeve izvoze in deterministične nadomestitve zunanjih API. Končna preverjanja so zapisana v `VERIFICATION.md`.
