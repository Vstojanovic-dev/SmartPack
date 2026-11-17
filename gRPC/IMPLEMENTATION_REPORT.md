# Izveštaj: SmartPack – Naloga 5, gRPC

## Implementacija i datoteke

Implementirana je nezavisna Streamlit aplikacija povezana sa sinhronim Python gRPC serverom. Samo server učitava postojeći `Parser/data/packing_data.json`; prethodne vežbe i parser nisu menjani. Nisu potrebni API ključevi, baza ili Docker. Nije napravljen commit ili push.

Sve nove datoteke su u `gRPC/`: `packing.proto`, generisani `packing_pb2.py` i `packing_pb2_grpc.py`, `requirements.txt`, `data.py`, `server.py`, `client.py`, `app.py`, `README.md`, ovaj izveštaj i testovi `tests/test_data.py`, `tests/test_server.py`, `tests/test_integration.py`, `tests/test_app.py`.

Loader proverava UTF-8 JSON, normalizuje razmake, uklanja prazne i neispravne stavke, spaja ponovljene kategorije i uklanja duplikate čuvajući nazive i redosled. Izvor se ponovo učitava pri svakom zahtevu. Nedostajući/neispravni podaci vraćaju `FAILED_PRECONDITION`, nepostojeće kategorije `NOT_FOUND`, prazni zahtevi `INVALID_ARGUMENT`, neočekivane greške `INTERNAL`.

## Servis

| RPC | Tip | Ulaz | Izlaz | Provera |
| --- | --- | --- | --- | --- |
| `GetCategories` | unary | `EmptyRequest` | `CategoriesResponse` | uspešno, stvarna mrežna komunikacija |
| `GetItemsByCategory` | unary | `CategoryRequest` | `ItemsResponse` | uspešno, filtriranje i greške |
| `SearchItems` | unary | `SearchRequest` | `ItemsResponse` | uspešno, delimična pretraga i veličina slova |
| `StreamPackingItems` | server streaming | `StreamItemsRequest` | pojedinačni `PackingItem` | uspešno, dostava pre završetka i otkazivanje |

Klijent vraća stvarni gRPC iterator sa metodom `cancel()`. UI iterira direktno kroz dolazne poruke i ažurira dva `st.empty()` prikaza za listu i brojač; nema lokalnog kašnjenja ili prethodnog učitavanja cele liste. Stream se otkazuje u `finally`, kanal se zatvara kontekstnim menadžerom. Opcioni `--demo-delay 0.15` odlaže slanje na serveru.

## Testiranje

Iz `D:\SmartPack\gRPC` izvršeno:

```powershell
& ../.venv/Scripts/python.exe -m pip install -r requirements.txt
& ../.venv/Scripts/python.exe -m grpc_tools.protoc -I. --python_out=. --grpc_python_out=. packing.proto
& ../.venv/Scripts/python.exe -m unittest discover -s tests -v
& ../.venv/Scripts/python.exe -m compileall -q .
& ../.venv/Scripts/python.exe -m pip check
```

Poslednji kompletan skup: **20 testova, 20 uspešnih, 0 neuspešnih**, 8,047 s. Kompilacija je uspešna; `pip check`: `No broken requirements found.` Instalacija i generisanje stubova prethodno su uspešno izvršeni u istom okruženju (Python 3.14, grpcio/grpcio-tools 1.85.1, protobuf 7.36.2, Streamlit 1.67.0).

Testovi obuhvataju loader, protobuf round trip, validaciju, statuse, sva četiri stvarna RPC poziva, promene izvora, nedostupan server i oslobađanje serverskog radnika pri otkazivanju. Sinhronizovani integracioni test potvrđuje da prva poruka stiže dok server još nije završio. Sedam AppTest testova koristi pravi server na slobodnom lokalnom portu. Dodatna sinhronizacija blokira server nakon prve poruke sve dok UI ne ažurira `Prejeti predmeti: 1`, čime se proverava ažuriranje tokom prijema, a ne samo završni rezultat.

Pre implementacije aplikacije četiri nova testa očekivano nisu prošla jer `app.py` nije postojao; nakon implementacije prošla su sva četiri. Pri proširenju testova jedna provera bila je slučajno premeštena u drugi test; ispravljeno je mesto provere i ponovljen ceo skup. Konačni rezultat nema neuspešnih testova. Streamlit AppTest ispisuje standardno upozorenje `missing ScriptRunContext` za glavnu test nit; aplikacija ne prijavljuje izuzetak.

Regresije prethodnih vežbi, proverene odvojeno: LLM 35/35, Parser 17/17, Open-Data 19/19 i XML-JSON 30/30. LLM je pokrenut iz `D:\SmartPack` komandom `& .\.venv\Scripts\python.exe -m unittest discover -s LLM/tests -v`. Parser i Open-Data pokrenuti su iz svojih foldera komandom `& ../.venv/Scripts/python.exe -X utf8 -m unittest discover -s tests -v`; XML-JSON sa `$env:PYTHONUTF8='1'` pa `& ../.venv/Scripts/python.exe tests.py`. Početni Parser pokušaji zahtevali su instalaciju postojećih zavisnosti (`bs4`) i UTF-8 izlaz. XML-JSON pokušaj sa samo `-X utf8` imao je 6 neuspeha i 1 grešku zbog kodiranja u podprocesima; promenljiva okruženja rešila je svih 30 bez izmene izvornog koda. Testom obnovljene postojeće izlazne datoteke vraćene su na početno stanje.

## Stvarni Wikivoyage podaci

Stvarni server i klijent su pokrenuti na lokalnom slobodnom portu. Sva četiri RPC odgovora poređena su sa nezavisno pročitanim stvarnim JSON-om: **8 kategorija, 28 stavki**. `GetItemsByCategory('Baggage / Pack expecting complications')` vratio je 5 stavki. Pretraga `charger` vratila je jedan rezultat: `battery chargers and travel power adapters for any electrical device you may use`, kategorija `See and do / Power supplies`. Streaming svih kategorija vratio je **28 zasebnih protobuf poruka** u izvornom redosledu.

Izvršena dodatna provera:

```powershell
& D:/SmartPack/.venv/Scripts/python.exe C:/Users/Veljko/AppData/Local/Temp/smartpack-grpc-sdd/real-data-smoke.py
```

## Streamlit

Automatski AppTest proverio je učitavanje kategorija preko gRPC-ja, promenu kategorije, pretragu i prazne rezultate, odbijanje praznog unosa, ponovljeno pretakanje bez duplikata, zadržavanje rezultata pri rerun-u, dinamički brojač i ponovno povezivanje nakon pokretanja servera. Poseban mrežni test prekida stream posle prve poruke statusom `DEADLINE_EXCEEDED`: UI zadržava primljenu stavku, prikazuje slovenačku poruku „Časovna omejitev zahteve je potekla. Poskusite znova.” i ne prikazuje lažan uspešan završetak. `UNAVAILABLE` zasebno prikazuje zahtevanu poruku o pokretanju servera. Nema automatskog pokretanja streama.

Stvarna browser provera na lokalnom Streamlit portu 8505 obuhvatila je izbor kategorije Navigation, tačan rezultat pretrage CHARGER, izbor svih osam kategorija i stvarni prikaz streama u toku: poruka „Pretakanje podatkov...”, brojač 2 sa dve stavke, zatim 20, pa konačno 28 i uspešan završetak. Snimak interfejsa je vizuelno pregledan. Zaustavljen server i Ponovno poveži prikazali su tačnu slovenačku poruku bez traceback-a; ponovno pokretanje servera vratilo je vezu. Ta provera je otkrila reset izbora usled Streamlit čišćenja neiscrtanih widget-a. Ispravljeno je zadržavanjem poslednjih stvarno primljenih kategorija i prikazom kontrola i tokom prekida, uz onemogućene nove zahteve. Regresioni AppTest prvo nije prošao, zatim je potvrdio očuvanje kategorije, upita i multiselect izbora nakon ponovnog povezivanja. Završna browser provera ispravke uspešno je izvršena: posle zaustavljanja stvarnog servera i klika Ponovno poveži ostali su prikazani Navigation, upit charger i svih osam izabranih kategorija; posle ponovnog pokretanja servera bez demonstracionog kašnjenja i ponovnog povezivanja svi izbori su očuvani, kao i prethodni brojač 28.

## Pokretanje u Windows PowerShell-u

Instalacija (iz postojećeg korenskog virtualnog okruženja, bez aktivacije):

```powershell
Set-Location D:\SmartPack\gRPC
& ../.venv/Scripts/python.exe -m pip install -r requirements.txt
```

Terminal 1:

```powershell
Set-Location D:\SmartPack\gRPC
& ../.venv/Scripts/python.exe server.py --demo-delay 0.15
```

Terminal 2:

```powershell
Set-Location D:\SmartPack\gRPC
& ../.venv/Scripts/python.exe -m streamlit run app.py
```

Testovi:

```powershell
Set-Location D:\SmartPack\gRPC
& ../.venv/Scripts/python.exe -m unittest discover -s tests -v
```

## Preostala ograničenja

Nema poznatih funkcionalnih problema u automatski proverenom ponašanju. Ovo je lokalni demonstracioni servis bez TLS-a i autentifikacije, sa 5-sekundnim unary i 60-sekundnim stream timeout-om. Potreban je postojeći ispravan parserov JSON. Nazivi podataka ostaju engleski, interfejs je slovenački. Browser provera, uključujući očuvanje izbora i brojača posle stvarnog prekida i ponovnog povezivanja, uspešno je završena.

Završna pregledna ispravka razdvojila je istek vremena od nedostupnog servera. Izmenjeni test prvo je pao zbog stare poruke, zatim je nakon ispravke `test_app.py` prošao 7/7 (5,885 s), a kompletan skup 20/20 (8,047 s), bez neuspeha. Komande: & ../.venv/Scripts/python.exe -m unittest discover -s tests -p test_app.py -v i & ../.venv/Scripts/python.exe -m unittest discover -s tests -v iz D:\SmartPack\gRPC.