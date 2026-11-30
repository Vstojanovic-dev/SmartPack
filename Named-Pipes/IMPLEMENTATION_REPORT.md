# SmartPack — završni izveštaj za Nalogu 7

Provera je izvršena 30. novembra 2026. na Windowsu, uz Python 3.14.0, Streamlit 1.67.0, pandas 2.3.3 i pywin32 312.

## A. Rad subagenata

| Subagent | Izvršeni zadatak |
|---|---|
| Architecture & Repository Analysis | Pregledao lokalni repozitorijum, prethodne vežbe i zavisnosti. Predložio strukturu samostalne komponente, JSON ugovor i kriterijume za IPC. |
| Business Logic Developer | Implementirao `models.py`, `default_data.py`, `luggage_analyzer.py`, `tests/test_analyzer.py` i `tests/test_validation.py`. |
| IPC & Named Pipes Developer | Implementirao `pipe_protocol.py`, `pipe_transport.py`, `pipe_client.py`, `pipe_server.py` i pripadajuće testove sa zasebnim procesima. |
| Streamlit UI Developer | Implementirao `app.py` i `tests/test_app.py`. Proverio stanje sesije, uređivanje i oporavak kroz AppTest. |
| QA & Code Review | Nezavisno pregledao novu komponentu, pokrenuo svih 68 testova i proverio 64 zahteva iz osam klijentskih niti preko zasebne lokalne cevi. Proverio je i povezivanje pre poziva `ConnectNamedPipe`. |

Glavni agent je usaglasio ugovor, integrisao komponente, izvršio provere u Chrome-u, ispravio nalaz QA i ponovio kompletan skup testova. Početne IPC provere otkrile su problem sa slovenačkim tekstom pri preusmerenju terminalskog izlaza i čekanje na nezapočetu operaciju posle trenutne Win32 greške. Ispravke eksplicitno koriste UTF-8 za terminal i ograničavaju otkazivanje na operacije koje Win32 označi kao aktivne. QA je zatim reprodukovao trku pri `Ctrl+C` između pokretanja operacije i čitanja njenog statusa. Obrada signala sada beleži zahtev za gašenje, a I/O petlja ga izvršava kada može bezbedno da otkaže operaciju i sačeka njen završetak.

## B. Funkcionalnosti

- Tri vrste prtljaga, promenljive početne težine i ograničenja, 12 početnih predmeta i vraćanje podrazumevanih vrednosti za izabranu vrstu.
- Uređivanje naziva, kategorije, količine i težine po jedinici, dodavanje i brisanje redova i očuvanje unosa tokom rada u istoj sesiji.
- Serverski proračun u celim gramima, uključujući praznu listu, broj jedinica, ukupnu težinu, preostalu težinu ili prekoračenje, težinu po kategorijama i najteži red i kategoriju.
- Prikaz rezultata u kilogramima, stvarni procenat iskorišćenosti i grafikon iz serverskog odgovora. Traka napretka prikazuje najviše 100%.
- Status veze, kontrolisane greške, ponovni pokušaj i skrivanje zastarelog rezultata posle izmene ili neuspešne analize.

## C. Nove datoteke

Sve datoteke su u `Named-Pipes/`.

| Datoteka | Namena |
|---|---|
| `app.py` | Samostalni Streamlit interfejs na slovenačkom. |
| `default_data.py` | Početne vrednosti za prtljag i predmete. |
| `models.py` | Modeli i validacija ulaznih podataka. |
| `luggage_analyzer.py` | Serverski proračun i agregacija težina. |
| `pipe_protocol.py` | UTF-8 JSON, granice poruka i provera odgovora. |
| `pipe_transport.py` | Win32 operacije, rokovi, otkazivanje i prava pristupa. |
| `pipe_client.py` | Klijentski zahtev, korelacija odgovora i poruke o greškama. |
| `pipe_server.py` | Zaseban serverski proces, validacija i obrada zahteva. |
| `requirements.txt` | Zavisnosti komponente. |
| `README.md` | Slovenačko uputstvo, pokretanje i primer razmene. |
| `IMPLEMENTATION_REPORT.md` | Ovaj izveštaj. |
| `tests/test_analyzer.py` | Matematička ispravnost i rubni slučajevi. |
| `tests/test_validation.py` | Dozvoljene i neispravne ulazne vrednosti. |
| `tests/test_protocol.py` | Format, serijalizacija, granice i korelacija poruka. |
| `tests/test_pipe_client.py` | Izolovani testovi klijenta i Win32 grešaka. |
| `tests/test_integration.py` | Stvarna komunikacija između procesa na Windowsu. |
| `tests/delayed_pipe_peer.py` | Testni vršnjak preko stvarne cevi za kašnjenje, prekid i blokirano slanje. |
| `tests/test_app.py` | Streamlit AppTest sa zamenjenim Named Pipes klijentom. |

## D. Named Pipes komunikacija

Klijent otvara lokalnu dvosmernu cev `\\.\pipe\smartpack_luggage_analyzer`. Server prihvata samo lokalne veze pod istim Windows korisnikom. Za svaki zahtev klijent otvara novu vezu. Poruka počinje četvorobajtnom little-endian dužinom UTF-8 JSON sadržaja. Najveća poruka ima 256 KiB, a čitanje i pisanje rade u delovima od najviše 4.096 bajtova. Server na istoj vezi vraća rezultat ili strukturisanu grešku. Klijent proverava `request_id`, tipove i potrebna polja odgovora. [Microsoft Learn — Named Pipes](https://learn.microsoft.com/en-us/windows/win32/ipc/named-pipes)

Klijent podrazumevano koristi zajednički rok od tri sekunde za povezivanje, slanje i prijem. Zauzeta ili još nepostojeća cev proverava se u kratkim intervalima. Asinhroni Win32 I/O omogućava otkazivanje operacije i čekanje da se završi pre zatvaranja njenih resursa. Posle odgovora server najviše jednu sekundu čeka da klijent pročita odgovor i zatvori vezu, jer prerani `DisconnectNamedPipe` odbacuje nepročitane bajtove. Posle greške u vezi sledeći korisnički pokušaj otvara novu vezu. [Microsoft Learn — Overlapped Pipe I/O](https://learn.microsoft.com/en-us/windows/desktop/ipc/synchronous-and-overlapped-input-and-output) [Microsoft Learn — DisconnectNamedPipe](https://learn.microsoft.com/en-us/windows/win32/api/namedpipeapi/nf-namedpipeapi-disconnectnamedpipe)

## E. Rezultati testiranja

| Skup | Uspešni | Neuspešni | Preskočeni |
|---|---:|---:|---:|
| Jedinični i izolovani testovi, uključujući validaciju, protokol i klijenta | 47 | 0 | 0 |
| Streamlit AppTest | 11 | 0 | 0 |
| Stvarni Windows IPC integracioni testovi | 10 | 0 | 0 |
| **Ukupno za Nalogu 7** | **68** | **0** | **0** |
| Regresija prethodnih vežbi i portala | 134 | 0 | 0 |

Kompilacija je prošla, a `pip check` je potvrdio da su zavisnosti usklađene. AppTest je pri radu izvan pokrenutog Streamlit servera ispisao standardna upozorenja `missing ScriptRunContext`. Chrome provera je prošla na stvarnoj aplikaciji. Obuhvatila je promenu vrste prtljaga i obe težine, izmenu količine i težine, dodavanje i brisanje reda, reset, prikaz grafikona i trake, oba ishoda ograničenja i skrivanje zastarelog rezultata. U istoj otvorenoj sesiji proveren je rad sa ugašenim serverom, pokretanje i uspešan zahtev, zatim gašenje i ponovni start. Osnovni prikaz proveren je na širinama 375, 768 i 1440 px.

Iz `D:\SmartPack\Named-Pipes` izvršene su ove komande.

```powershell
..\.venv\Scripts\python.exe -m pip install -r requirements.txt
..\.venv\Scripts\python.exe -m compileall -q .
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
..\.venv\Scripts\python.exe -m unittest discover -s tests -p test_integration.py -v
..\.venv\Scripts\python.exe -m streamlit run app.py --server.headless true --server.address 127.0.0.1 --server.port 8577 --browser.gatherUsageStats false
..\.venv\Scripts\python.exe pipe_server.py --pipe-name '\\.\pipe\smartpack_luggage_analyzer_shutdown_256f60e2'
```

Chrome je automatizovan pomoću ECC Chrome DevTools i privremene Playwright skripte sa pravim klikovima i unosom. Skripta je pokretala `pipe_server.py` sa podrazumevanim imenom cevi. Iz korena je izvršeno `.\.venv\Scripts\python.exe -m pip check`, a za regresiju su pokrenuti skupovi portala i LLM-a, kao i `unittest discover -s tests` unutar `Parser`, `Open-Data` i `gRPC`. `XML-JSON/tests.py` je pokrenut iz privremene kopije jer generiše izlazne datoteke.

## F. Dokaz stvarne međuprocesne komunikacije

Klijent i server pokrenuti su kao odvojeni procesi. Strukturisani UTF-8 JSON zahtev i serverski odgovor stvarno su preneti kroz Windows Named Pipe. Kontrolni primer vratio je 4 jedinice, 2.510 g predmeta, 5.010 g ukupno, 4.990 g preostale težine i 50,1% iskorišćenosti. Kategorije imaju 1.010 g i 1.500 g, a najteži red je Prenosnik. Pri ograničenju od 4.000 g dobijeno je 1.010 g prekoračenja i 125,25% iskorišćenosti.

Stvarni testovi su potvrdili istek roka za odgovor posle prijema zahteva, istek roka pri blokiranom slanju, prekid serverskog procesa tokom čekanja i uspešno povezivanje posle njegovog pokretanja. Provereni su i višestruki zahtevi istom procesu, neispravan unos, prevelika poruka i poruke veće od jednog I/O bafera. Pri `Ctrl+C` server je ispisao `Strežnik je ustavljen.`, a alat je za prekinutu terminalsku sesiju prijavio izlazni kod 1. Naredno pokretanje pod identičnim imenom cevi vratilo je ispravan rezultat od 800 g za prazan ranac. Izolovani klijentski i AppTest testovi koriste kontrolisane zamene za svoje zavisnosti.

## G. Zahtevi profesora

| Originalni zahtev | Implementacija i dokaz |
|---|---|
| Uporabite poimenovane cevi za komunikacijo med dvema procesoma. | Lokalna Windows cev između Streamlita i serverskog procesa. Stvarni test proverava različite procese i povratni odgovor. |
| Pripravite primer, kjer vaša aplikacija komunicira s strežniškim procesom prek poimenovane cevi in prikaže rezultate komunikacije v aplikaciji. | Chrome prikazuje 7,74 kg ukupno, prekoračenje, iskorišćenost i grafikon posle analize uređenog spiska preko cevi. |
| Prepričajte se, da je komunikacija ustrezno obvladana, tudi če proces ni takoj na voljo, in da uporabniška izkušnja ostane nemotena. | Pravi Windows testovi proveravaju nedostupnost, rokove, prekid i oporavak. Chrome potvrđuje očuvanje unosa i ponovni pokušaj iz iste sesije. |
| Podatki, ki jih pošiljate naj se nanašajo na domeno vašega projekta in naj niso preenostavni. | Zahtev sadrži podešavanja prtljaga i listu predmeta sa kategorijama, količinama i težinama. Test potvrđuje grupisanje, proračun u celim gramima i prenos dužih zahteva i odgovora. |

## H. Pokretanje na Windowsu

Prvi PowerShell terminal instalira zavisnosti i pokreće server. Ako okruženje iz korena repozitorijuma već postoji, koristi se ono.

```powershell
Set-Location 'D:\SmartPack\Named-Pipes'
if (-not (Test-Path '..\.venv\Scripts\python.exe')) { python -m venv '..\.venv' }
..\.venv\Scripts\python.exe -m pip install -r requirements.txt
..\.venv\Scripts\python.exe pipe_server.py
```

Drugi PowerShell terminal pokreće aplikaciju. Otvorite adresu koju ispiše Streamlit.

```powershell
Set-Location 'D:\SmartPack\Named-Pipes'
..\.venv\Scripts\python.exe -m streamlit run app.py
```

```powershell
Set-Location 'D:\SmartPack\Named-Pipes'
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## I. Ručna provera pre predaje

1. Otvorite Streamlit sa ugašenim serverom. Promenite vrstu prtljaga i nekoliko stavki tabele.
2. Kliknite **Analiziraj prtljago**. Proverite poruku o nedostupnosti i očuvanje unosa.
3. Pokrenite server. U istom prozoru ponovite analizu i proverite metrike, traku i grafikon.
4. Promenite ograničenje ispod prikazane ukupne težine. Potvrdite da se prethodni rezultat sklanja, a nova analiza prikazuje prekoračenje.
5. Zaustavite server sa `Ctrl+C`, pokušajte analizu i pokrenite ga ponovo. Pokušajte još jednom iz iste sesije i proverite da je rezultat vraćen.
6. Kliknite **Ponastavi privzete vrednosti**. Proverite početne težine izabrane vrste i početni spisak.

## J. Ograničenja i status predaje

Server obrađuje jednog klijenta istovremeno. Težine su procene, a tačnost analize zavisi od unosa. Tekst aplikacije je na slovenačkom, uz sistemske oznake ugrađenih Streamlit kontrola, poput `Add row`, koje ispisuje sam okvir. Provera je izvedena u dostupnom Windows okruženju i Chrome-u. Nije rađeno poređenje sa referentnim snimcima ili potpuni audit pristupačnosti. Prethodne vežbe i zajednički portal nisu menjani. Commit i push nisu izvršeni.
