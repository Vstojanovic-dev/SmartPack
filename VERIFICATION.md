# Provera zajedničkog SmartPack portala

Datum: 17.11.2026. Okruženje: Windows, Python 3.14, Streamlit 1.67.0, pandas 2.3.3.

## Rezultat

Zajednički portal ima početnu stranicu i navigaciju za svih pet komponenti. Postojeće aplikacije i poslovna logika ponovo se koriste; parserov izvorni kod nije menjan. Izmene u LLM aplikaciji omogućavaju čitanje postojeće konfiguracije iz njenog direktorijuma, kompatibilan TOML import i sprečavaju gomilanje putanja pri navigaciji. Nisu napravljeni commit ni push.

**134 testa: 134 uspešna, 0 neuspešnih u završnim proverama.**

| Skup | Broj | Provera |
|---|---:|---|
| Zajednički portal | 13 | AppTest navigacija, XML izvozi, parser, konfiguracija, AI tok, očuvanje kontrolne liste, Open Data i pravi gRPC |
| XML/JSON | 30 | Postojeći skup |
| Parser | 17 | Postojeći skup |
| Open Data | 19 | Postojeći skup, ponovljen posle usklađivanja pandas verzije |
| LLM | 35 | Postojeći skup, ponovljen posle završnih izmena |
| gRPC | 20 | Postojeći skup sa stvarnom mrežnom komunikacijom i streamingom |

## Izvršene komande

Iz korena `D:\SmartPack`, za terminale sa slovenačkim znakovima korišćeno je `$env:PYTHONUTF8='1'`:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m unittest discover -s LLM/tests -v
.\.venv\Scripts\python.exe -m compileall -q app.py portal tests LLM/app.py
.\.venv\Scripts\python.exe -m pip check
```

Iz direktorijuma `Parser`, `Open-Data` i `gRPC`:

```powershell
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Iz `XML-JSON`: `..\.venv\Scripts\python.exe tests.py`. Njegove testovima izmenjene izlazne datoteke vraćene su na početno stanje.

Kompilacija je prošla. `pip check` je vratio `No broken requirements found.` Zajednička instalacija uskladila je pandas sa postojećim Open Data zahtevom `<3`. Pip je upozorio da privremeni direktorijum `~andas` nije uklonjen dok ranije pokrenute aplikacije koriste biblioteku; instalacija je završena uspešno. Taj direktorijum nije deo projekta. Standardna AppTest upozorenja `missing ScriptRunContext` nisu izuzeci aplikacije.

## Stvarne provere u pregledaču i preko interneta

- **Početna stranica:** svih pet veza vodi na interne stranice sa zajedničkom navigacijom.
- **XML/JSON:** prikazano 15 putovanja; izbor Barselone vraća 2. Pregledani su detalji i oba dugmeta za preuzimanje. Testovi potvrđuju da JSON i XML sadrže iste filtrirane zapise i ne prepisuju prethodne izvoze.
- **Parser:** prikazano 8 kategorija i 28 stavki sa pripisom izvora. Stvarni postojeći parser preuzeo je robots.txt i Wikivoyage HTML i dobio isti broj kategorija/stavki; tokom ove provere produkcioni JSON nije prepisan. Uspešno čuvanje i očuvanje stare datoteke pri neuspehu provereni su kroz UI test sa privremenom datotekom.
- **Open Data:** stvarni SURS PC-Axis prenos obradio je 12.946 redova za 197 opština, godine 2020–2026. U pregledaču su provereni grafikoni za septembar 2026, prikaz Top 10 kao tabele i poređenje Ljubljane sa Piranom.
- **Geoapify:** stvarni API poziv prepoznao je `Barcelona, CT, Spain`.
- **Open-Meteo:** zaseban stvarni HTTP API poziv pribavio je prognozu za 17–19.11.2026. Pregledana je tabela sa tri dnevna zapisa, temperaturama, padavinama, verovatnoćom padavina, WMO kodovima i vetrom. Vremenska prognoza ne nastaje u LLM-u.
- **Gemini:** jedan stvarni zahtev iz zajedničkog interfejsa, koristeći postojeće ključeve bez njihovog prikazivanja, generisao je 10 stavki u 5 kategorija za trodnevni put u Barselonu. Provereni su JSON dugme za preuzimanje i napredak `Spakirano: 1 / 10`, koji je ostao sačuvan nakon prelaska na XML stranicu i povratka.
- **gRPC:** zajednička stranica komunicirala je sa stvarnim serverom. Pretraga `charger` vratila je stvarnu stavku. Streaming svih kategorija pokazao je brojač 2 tokom prijema, zatim završio sa 28 pojedinačnih poruka i porukom o uspešnom završetku.

## Pokretanje

`start.bat` je izvršen iz `C:\Users\Veljko\AppData\Local\Temp`, uz `STREAMLIT_SERVER_PORT=8506` da test ne zauzme port ranije pokrenute aplikacije. Izlazni kod je bio 0; portal na 8506 je vratio zdravstveni status `ok` i prikazao početnu stranicu. Postojeći gRPC proces na 50051 ostao je isti; pokretač je proverio pravi `GetCategories` RPC i nije pokrenuo duplikat. Nova grana pokretanja servera nije zahtevala gašenje korisnikovog postojećeg servera tokom ove provere.

Za redovno korišćenje dvokliknuti `start.bat`. Pokreće gRPC ako nije već dostupan, zatim korenski `app.py`. Uobičajeni Streamlit port je 8501, a stvarni URL se ispisuje u konzoli.

## Granice provere

Spoljni servisi su stvarno radili tokom provere; njihova buduća dostupnost zavisi od mreže, kvota i važenja ključeva. Automatski testovi spoljne API-je zamenjuju kontrolisanim odgovorima, dok gRPC testovi koriste stvarne lokalne sokete. Python 3.10 TOML fallback proveren je simulacijom importa; nije pokretan zaseban Python 3.10 interpreter. Početni razvojni testovi otkrili su probleme sa konfiguracijom, rastom putanja i izolacijom testa; ispravljeni su i završni skupovi prolaze. Nezavisna revizija nakon ispravki nema otvorenih nalaza.
