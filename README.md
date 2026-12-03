# Momentum-screener för svenska aktier

Ett Python-skript som varje vecka går igenom en lista svenska aktier och tar fram de som har starkast momentum och samtidigt ligger i upptrend. Resultatet är en topplista med kandidater att granska vidare, inte köprekommendationer.

## Så fungerar den

**1. Hämtar data.** Två års dagliga kurser för varje aktie i `tickers_se.csv`, från Yahoo Finance. Kurserna är justerade för utdelningar och splittar.

**2. Mäter fyra saker per aktie.**

| Mått | Vad det betyder | Varför |
|---|---|---|
| `mom_12_1` | Avkastning senaste 12 månaderna, exklusive senaste månaden | Huvudmåttet för momentum. Senaste månaden hoppas över eftersom aktier på mycket kort sikt tenderar att studsa tillbaka |
| `mom_6m` | Avkastning senaste 6 månaderna | Fångar nyare styrka |
| MA50 / MA200 | 50- och 200-dagars glidande medelvärde | Visar om aktien är i upp- eller nedtrend |
| Volatilitet | Hur mycket kursen svänger, på årsbasis | Används för positionsstorlek: högre volatilitet → mindre position |
| Omsättning | Snitt i kronor per dag senaste 20 dagarna | Illikvida aktier är dyra att köpa och sälja |

**3. Filtrerar bort** aktier som:
- ligger under sitt 200-dagars medelvärde (nedtrend)
- har 50-dagars under 200-dagars medelvärde ("death cross-läge")
- omsätter under 5 MSEK per dag

**4. Rankar** de som är kvar. Varje aktie får en percentilrank (0–100 %) på 12-1-momentum och på 6-månadersmomentum, och poängen är snittet av de två. Rank i stället för råa procent gör att en enda extrem aktie inte förvränger allt.

Rapporten visar också vilka som är **nya** på topplistan och vilka som **fallit ur** sedan förra körningen, och ger dina innehav säljsignaler (se nedan).

## Installation på hemmaservern (Ubuntu)

Koden och datan ligger i två olika mappar – blanda inte ihop dem:

| | Sökväg | Innehåll |
|---|---|---|
| **Kodmappen** | `~/screener` | `.py`-filerna (inklusive `ikoner.py` med appikonerna), `tickers_se.csv`, `venv/`. Det här är git-repot. |
| **Datamappen** | `/srv/storage/screener` (standard) | Dina innehav, affärer, rapporter, kurser och nyckeltal. Ingen kod här. |

Datamappens sökväg ändras med `utmapp` i `KONFIG` i `screener.py` och med `SCREENER_UTMAPP` i `screener-web.service`. Båda måste peka på samma mapp.

```bash
# 1. Koden
git clone git@github.com:<användare>/stock-screener.git ~/screener
cd ~/screener
python3 -m venv venv
./venv/bin/pip install yfinance pandas numpy flask waitress

# 2. Datamappen (användaren som kör skripten måste kunna skriva där)
sudo mkdir -p /srv/storage/screener
sudo chown $USER /srv/storage/screener

# 3. Svensk tid – cron och tidsstämplar följer serverns klocka
sudo timedatectl set-timezone Europe/Stockholm
sudo systemctl restart cron

# 4. Testa utan internet, sedan på riktigt
./venv/bin/python screener.py --demo
./venv/bin/python screener.py
```

Kör alltid skripten med `./venv/bin/python` (eller efter `source venv/bin/activate`). Systemets `python3` saknar paketen.

### Datamappens innehåll

Undermapparna skapas automatiskt första gången de behövs.

| Fil / mapp | Vad | Får raderas? |
|---|---|---|
| `innehav.csv` | Dina innehav | Nej |
| `affarer.csv` | Dina avslutade affärer | Nej |
| `isin_tickers.csv`, `.import_installningar.json` | Dina val vid Avanza-importen | Nej (annars får du välja om) |
| `nyckeltal/ÅÅÅÅ-MM-DD.csv` | Daglig historik av nyckeltal – går inte att återskapa | **Aldrig** |
| `screener_ÅÅÅÅ-MM-DD.csv` | All data från varje veckokörning; används för veckojämförelse, marknadsbredd och utvärdering | Nej |
| `rapport_ÅÅÅÅ-MM-DD.html` / `.md` | Veckorapporterna (arkivet) | Ja, men de är små |
| `senaste.html` | Senaste veckorapporten, skrivs över varje vecka | – |
| `kurser.csv` | Stängningskurser för grafer och utveckling | Ja – återskapas vid nästa körning |
| `backup/` | Säkerhetskopior från Avanza-importen. Bara de 10 senaste per fil behålls, äldre raderas automatiskt | Ja |
| `strategier/<strategi>/` | Strategiernas låtsasportföljer: innehav, affärslogg och tillstånd | Nej – raderas den börjar strategin om från noll |
| `insyn/ÅÅÅÅ-MM.csv` | Insynsaffärer från FI:s insynsregister, en fil per månad – från `insamling.py` | **Aldrig** (historiken går att hämta om, men inte om FI tar bort den) |
| `blankning/` | `senaste.csv` = dagens blankning per bolag, `andringar.csv` = alla förändringar sedan start (append) – går inte att återskapa | **Aldrig** |
| `rapporter/` | `historik.csv` = senaste kända läget per rapport. `andringar.csv` = bara nya och ändrade rader, läggs till varje vecka. `2026-10-19.csv` = startläget från första hämtningen | **Aldrig** |
| `koppling_lei.csv` | Koppling LEI-kod → bolag för blankningen, byggs om varje vecka av `signaler.py` | Ja – byggs om |
| `analys/` | Resultat från `rapportanalys.py` och `insideranalys.py` | Ja – skapas om |
| `backtest/` | Resultat från `backtest.py` (en mapp per period) och 5 års kurser i `backtest/data/` | Ja – skapas om vid nästa backtest |
| `strategier_demo/` | Påhittade strategiportföljer från `screener.py --demo` | Ja |
| `nyckeltal_demo/` | Påhittad data från `nyckeltal.py --demo` | Ja |
| `.sok_historik.json` | Senaste sökningarna på Sök-sidan | Ja |

Säkerhetskopiera datamappen, inte bara git-repot – det är där allt som inte går att återskapa ligger.

## Webbsidan: veckans rapport och dina innehav

`app.py` är en liten webbserver som visar veckans rapport, dina innehav med säljsignaler och en detaljsida med kursgraf för varje aktie. Den använder runt 50 MB RAM.

Starta den som en tjänst så att den alltid körs, även efter omstart:

```bash
sudo cp screener-web.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now screener-web
```

Öppna sedan `http://<serverns-ip>:8080` i webbläsaren. Status och fel ser du med `systemctl status screener-web` och `journalctl -u screener-web -f`.

Kontrollera att `User` och sökvägarna i `screener-web.service` stämmer (filen förutsätter användaren `blixt` och mappen `/home/blixt/screener`). Vill du kräva lösenord avkommenterar du raden `SCREENER_LOSEN`. Kör du brandvägg (`ufw`) behöver port 8080 öppnas för hemnätet: `sudo ufw allow from 192.168.0.0/16 to any port 8080`.

**Exponera inte porten mot internet.** Vill du nå sidan utifrån, använd Tailscale.

### Sidorna

- **Veckans rapport** – samma som `senaste.html`. Klicka på en ticker för att se dess graf.
- **Mina innehav** – lägg till ett köp (ticker, typ, datum, kurs, antal) eller ta bort ett. Kurserna hämtas direkt när du lägger till, och knappen *Uppdatera kurser* hämtar dagens kurser. Rankningen uppdateras bara vid veckokörningen.
- **Aktiesida** – två flikar. *Översikt*: kursgraf med MA50, MA200, köpkurs och stoppnivå; omsättning per dag senaste året (staplar, 20-dagarssnitt, toppar över 3× snittet färgade och rapportdagar som streckade linjer – en topp utan rapport kan vara värd att undersöka); momentum, status för varje säljregel, dagar till nästa rapport (röd inom 14 dagar) och insiderhandel och blankning. Omsättningen hämtas från Yahoo första gången aktien öppnas varje dag. *Nyckeltal*: värderings- och kvalitetspoäng mot sektorn, varje mått med sektormedian, analytikerdata, rapportdatum och ägande (se nedan). Adressen `…/aktie/VOLV-B.ST#nyckeltal` öppnar fliken direkt.
- **Utveckling** – portföljens tidsviktade avkastning mot index (momentum, kärna eller hela portföljen, valfri period) och alla avslutade affärer med träffsäkerhet, snittvinst och snittförlust.
- **Sök** – skriv en ticker eller ett bolagsnamn (t.ex. *volvo*, *VOLV-B.ST* eller *ADCT*). Sidan hämtar färska kurser från Yahoo och kör samma köpregler som screenern: omsättning, trendfilter, plats i rankningen och urvalsreglerna. Platsen räknas mot senaste veckorapportens godkända aktier, så den visar var aktien hade hamnat. Svaret är **KÖPLÄGE** (klarar allt och är topp 20), **BEVAKA** (godkänd men plats 21–40 eller bryter en urvalsregel) eller **INTE KÖPLÄGE**. Sidan visar också var den släpande stoppen skulle börja om du köper idag, och har samma Nyckeltal-flik som aktiesidan. Fungerar även för utländska aktier – omsättningen räknas om till kronor.
- **Strategier** – låtsasportföljer som följer varje strategi exakt, utan riktiga pengar (se *Strategier* nedan). Graf och tabell jämför strategierna med varandra, med din egen momentumportfölj och med index. Klicka på en strategi för dess innehav, beslut och affärslogg.
- **Backtest** (länk överst på Strategier) – hur de prisbaserade strategierna hade gått tidigare, för varje period du kört `backtest.py` för (se *Backtest* nedan).
- **Arkiv** – tidigare veckorapporter, även som .md.
- **Status** (knappen *Data* uppe till höger) – visar om insamlingen går som den ska. Knappen är grön när allt är aktuellt och blir röd med namnet på det som släpar när:
  - **Nyckeltal** har missat mer än en handelsdag. Dagens fil räknas först efter kl. 19, eftersom cron kör 18:30.
  - **Veckorapporten** är äldre än 8 dagar.
  - **Kurserna** är äldre än 9 dagar.

  Sidan `/status` visar datum och antal filer för varje del. Vid rött: kontrollera cron (`crontab -l`) och loggfilerna i datamappen. Nyckeltalsdagar som missas går inte att hämta i efterhand.

### Importera från Avanza

Det rekommenderade sättet att lägga in innehav. Under **Mina innehav → Importera transaktioner**:

1. Exportera dina transaktioner från Avanza (Transaktioner → välj hela perioden → Exportera transaktioner).
2. Ladda upp .csv-filen.
3. Granska: välj vilka konton som ska räknas, kontrollera tickern för varje värdepapper och välj typ. Fonder och annat utan Yahoo-ticker väljer du *hoppa över* för.
4. Klicka Importera.

Varje köp blir ett eget innehav med exakt datum och kurs, inklusive courtage. Försäljningar dras från de äldsta köpen först (FIFO) och hamnar i historiken. Avanza räknar med genomsnittskurs (GAV), så resultatet per affär kan skilja sig något från Avanzas, men totalen blir densamma. Insättningar, utdelningar och skatt hoppas över.

Importen ersätter `innehav.csv` och `affarer.csv`. De gamla sparas först i `backup/` (de 10 senaste behålls). Kopplingen ISIN → ticker och dina val av typ sparas i `isin_tickers.csv`, så nästa import går på några sekunder. Exportera alltid hela historiken.

Tickern hittas i första hand i sparade kopplingar, sedan i `tickers_se.csv` (om den skapats med `uppdatera_tickers.py`, som nu även sparar ISIN) och sist via en sökning hos Yahoo.

### Sälja

Klicka **Sälj** på ett innehav och ange säljdatum, kursen du fick och antal. Säljer du en del (till exempel vid trimning) ligger resten kvar som innehav. Den sålda delen sparas i `affarer.csv` och syns under Utveckling. **Ta bort** finns kvar för felinmatningar och sparar ingenting.

### Utveckling mot index

Utvecklingen räknas som tidsviktad avkastning: varje dag räknas avkastningen på det du ägde, så köp och försäljningar flyttar inte kurvan. Köpdagen räknas från din köpkurs och säljdagen till din säljkurs. Utländska aktier räknas om till kronor med dagens växelkurs.

Jämförelseindex är `^OMXSPI` (hela Stockholmsbörsen). Det kan ändras till `^OMX` (OMXS30) med `JAMFORELSEINDEX` i `innehav.py`. Båda är prisindex utan utdelningar, så index ser ungefär 3 procentenheter per år sämre ut än en indexfond. Dina aktiekurser är däremot justerade för utdelningar, vilket gör jämförelsen något för fördelaktig för dig.

Kurshistorik för dina innehav, sålda aktier och index hämtas 5 år bakåt och sparas i `kurser.csv`. Innehav köpta tidigare än så räknas från första kända kurs.

### Typer av innehav

- **momentum** – hobbydelen. Säljreglerna gäller och ger beslut: SÄLJ, SÄLJ VID MÅNADSGENOMGÅNG, BEVAKA, TRIMMA eller BEHÅLL.
- **kärna** – långsiktiga innehav. Signalerna visas som information men ger inget säljbeslut.
- **övrigt** – t.ex. tester av andra verktyg. Visas som information.

### Säljreglerna

Ändras i `REGLER` högst upp i `innehav.py`.

| Regel | Beslut | Kollas |
|---|---|---|
| Kursen under MA200 | SÄLJ | varje vecka |
| MA50 under MA200 | SÄLJ | varje vecka |
| Kursen −20 % från högsta stängning sedan köp (släpande stopp) | SÄLJ | varje vecka |
| Utanför topp 40 i screenern | SÄLJ VID MÅNADSGENOMGÅNG | en gång i månaden |
| Nära någon av gränserna ovan | BEVAKA | – |
| Positionen > 1,5 × jämn fördelning (minst 15 %) | TRIMMA | vid månadsgenomgång |

Köpregeln är topp 20, säljregeln topp 40. Bufferten emellan gör att en aktie som glider lite i rankningen inte säljs i onödan.

Resultatet räknas på kurs mot köpkurs, utan mottagna utdelningar. Utländska innehav räknas om till kronor med dagens växelkurs.

## På mobilen: app via Tailscale

Webbsidan fungerar som en app på telefonen (en PWA): på smal skärm flyttas menyn till en bottenrad, tabellerna visas som kort och graferna ritas i ett smalare format. Den kan läggas på hemskärmen och öppnas då i helskärm med egen ikon. Tailscale ger åtkomst hemifrån utan att någon port öppnas mot internet.

**1. Tailscale på servern**

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up            # öppna länken som visas och logga in
```

**2. Slå på HTTPS i Tailscale**

I Tailscales admin-konsol (login.tailscale.com) → **DNS**: slå på **MagicDNS** och **HTTPS Certificates**. HTTPS behövs för att telefonen ska kunna installera sidan som app.

**3. Publicera webbsidan i ditt tailnet**

```bash
sudo tailscale serve --bg 8080
tailscale serve status       # visar adressen, t.ex. https://linux-server.<ditt-tailnet>.ts.net
```

Inställningen ligger kvar efter omstart. Sidan nås bara från enheter inloggade i ditt tailnet – den är inte publik. Ta bort med `sudo tailscale serve --https=443 off`.

**4. Telefonen**

1. Installera Tailscale-appen och logga in med samma konto.
2. Öppna adressen från steg 3.
3. Lägg till på hemskärmen:
   - **iPhone (Safari):** Dela → *Lägg till på hemskärmen*
   - **Android (Chrome):** menyn ⋮ → *Installera app*

Utan nät visas senast öppnade versionen av varje sida (kan vara inaktuell), annars en offline-sida.

Tailscale räcker som skydd. Lösenordet `SCREENER_LOSEN` fungerar i webbläsaren men kan krångla i hemskärmsläget på iPhone.

## Nyckeltal varje dag

`nyckeltal.py` sparar värderings-, kvalitets- och analytikernyckeltal (bolagsvärde, EV/EBITDA, EV/Sales, P/E, P/B, marginaler, ROA, tillväxt, analytikernas vinstprognos och riktkurs, ägarandelar, rapportdatum, sektor m.m.) för alla aktier i tickerlistan och dina innehav. En fil per dag i `<utmapp>/nyckeltal/ÅÅÅÅ-MM-DD.csv`. Yahoo lämnar bara ut dagens nyckeltal, så historiken finns bara om den sparas löpande – den används senare för att backtesta ett värderingsfilter.

```bash
./venv/bin/python nyckeltal.py --demo    # test utan internet
./venv/bin/python nyckeltal.py           # dagens nyckeltal, tar några minuter
```

Efter körningen skrivs hur stor andel av aktierna som har varje mått ("Täckning"). Låg täckning för något mått betyder att Yahoo saknar det för många svenska bolag.

**Använd kolumnerna som slutar på `_k`** (`ev_ebit_k`, `ev_ebitda_k`, `ev_sales_k`, `ps_k`, `pb_k`), inte Yahoos färdiga kvoter. Yahoo har två fel som rättas här:

- **Valuta:** för bolag som rapporterar i euro eller dollar (ABB, AstraZeneca, Hexagon m.fl.) anger Yahoo kurs och börsvärde i kronor men omsättning, resultat och eget kapital i rapportvalutan – utan att växla. Kvoterna blir ungefär tio gånger fel.
- **Bolagsvärde:** Yahoos `enterpriseValue` är ibland helt fel. Vi räknar själva: börsvärde + (skulder − kassa) × växelkurs.

De korrigerade värdena räknas fram från råsiffrorna varje gång historiken läses in med `las_historik()`, så en framtida rättelse gäller automatiskt hela historiken. För banker och fastighetsbolag är EV-kvoter missvisande – använd `pb_k`.

### Värderings- och kvalitetspoäng (under utvärdering)

Visas i fliken Nyckeltal. **Poängen påverkar inte rankningen, köpreglerna eller säljreglerna** – `screener.py` och `innehav.py` läser aldrig nyckeltalen. (`screener.py` läser insyn och blankning, men bara för informationskolumnerna i rapporten.) Bara låtsasportföljerna B och C i `strategier.py` använder dem – aldrig veckorapporten eller dina egna säljsignaler. Under testperioden ska bara Översikt styra köp och försäljningar, så att utvärderingen av momentum blir ren.

Definitionen är bestämd i förväg (funktionen `poang()` i `nyckeltal.py`), så att ett kommande backtest testar exakt detta:

| | Värderingspoäng | Kvalitetspoäng |
|---|---|---|
| Vanliga bolag | snitt av percentilen för EBIT/EV, försäljning/EV och vinst/börsvärde | snitt av percentilen för ROA, bruttomarginal och rörelsemarginal |
| Banker, finans, fastighet | percentilen för eget kapital/kurs (inverterat P/B) | percentilen för ROE |

- Percentilen räknas inom sektorn; sektorer med färre än 8 bolag jämförs mot övriga sektorer. 100 = billigast/bäst i gruppen.
- Negativt resultat ger låg poäng i stället för att räknas bort. Flera aktieslag i samma bolag räknas som ett bolag.
- Planerad utvärdering efter ~6 månader: A) bara momentum, B) momentum men utan de 20 % dyraste i varje sektor, C) 70 % momentum + 30 % värdering. Ändring införs bara om både det historiska backtestet och den egna insamlade datan pekar åt samma håll.

Fält som saknas i äldre dagsfiler (t.ex. analytikerdata före 2026-10-19) visas som "–". Minikurvorna i fliken visas när minst fem dagars historik finns.

## Strategier: låtsasportföljer (pappershandel)

Det enda sättet att veta om en strategi fungerar är att se den gå framåt i tiden, där ingen kan ha facit i efterhand. Varje strategi har därför en egen låtsasportfölj som sköts av `strategier.py`. Den körs automatiskt i slutet av `screener.py` varje lördag och rör aldrig `innehav.csv` eller `affarer.csv`. Bara strategin *Daglig stopp* behöver en egen cron-rad (se *Köra automatiskt*).

**Reglerna är desamma som du följer** (om inte strategin säger annat):

- Boten beslutar en gång i veckan, på samma kurser som veckorapporten (fredagens stängning).
- Den säljer bara det reglerna säger: **SÄLJ** direkt (stopp, MA200, MA50 under MA200), **SÄLJ VID MÅNADSGENOMGÅNG** vid första körningen i en ny månad, och **TRIMMA** ned till jämn vikt. BEHÅLL och BEVAKA behålls.
- Den köper bara gröna rader (köpläge: plats 1–20 och klarar urvalsreglerna), i platsordning, tills den äger 20 aktier. Finns det färre gröna än lediga platser köps bara de som finns, och resten ligger kvar som kassa till nästa vecka. Äger den redan 20 som ska behållas händer ingenting.
- En aktie som säljs köps inte tillbaka samma vecka. Bara ett aktieslag per bolag.
- Startkapital 100 000 kr, lika vikt (varje köp är 1/20 av portföljens värde), hela aktier.
- Courtage 0,25 %, minst 1 kr (Avanza Mini), och 0,1 % spread på varje köp och sälj. Ändra `COURTAGE_PROCENT`, `COURTAGE_MINIMUM` och `SPREAD` överst i `strategier.py` om din courtageklass är en annan.
- Utdelningar räknas som återinvesterade (Yahoos justerade kurser), precis som på Utveckling-sidan.

**Strategierna.** Varje strategi ändrar en sak jämfört med Momentum v1 och svarar på en egen fråga:

| Strategi | Skillnad mot Momentum v1 | Frågan den svarar på |
|---|---|---|
| Momentum v1 | Ingen – exakt veckorapporten | Grundstrategin du följer |
| B: utan dyraste 20 % | Aktier bland de 20 % dyraste i sin sektor räknas som "klarar inte filtret" | Lönar det sig att undvika dyra aktier? |
| C: 70/30 momentum/värde | Rangordnas på 70 % momentumpoäng + 30 % värderingspoäng | Lönar det sig att väga in billighet? |
| Momentum + kvalitet | Rangordnas på 70 % momentumpoäng + 30 % kvalitetspoäng | Lönar det sig att väga in lönsamhet? |
| Topp 10 | 10 innehav (plats 1–10), dubbel vikt, säljs utanför topp 20 | Ger färre och starkare aktier mer? |
| Utan urvalsregler | Köper plats 1–20 även utan grön rad | Hjälper urvalsreglerna (uttänjd, likviditet, volatilitet)? |
| Daglig stopp | SÄLJ-reglerna (stopp, MA200, MA50) kollas varje vardag. Köp, månadsgenomgång och trimning sker fortfarande bara på lördagar | Räddar en snabbare stopp pengar, eller säljer den bara i onödan? |
| Månadsvis | Säljer, köper och trimmar bara första lördagen i varje ny månad. Däremellan rörs ingenting – inte heller vid stopp | Säljer veckobeslutet bort avkastning genom för många affärer? |
| Kvartalsvis | Som Månadsvis, men bara första lördagen i januari, april, juli och oktober | Ännu färre affärer – hur långsamt kan man vara? |
| Slumpportfölj | Köper slumpvisa aktier bland de godkända (som klarar trendfiltren). Ingen rankningsregel vid sälj – annars samma säljregler | Hur mycket ger ren tur? Måttstocken för alla andra |
| Insider 30 | Köper när insiders köpt netto (publicerat fredag–torsdag, första veckan i en köpvåg) och nästa rapport är 31–60 dagar bort. Omsättning minst 5 MSEK/dag. Säljer vid första veckokörningen 30 dagar efter rapporten. Inga trend- eller stoppregler | Vet insiders något om rapporten? (insideranalysen: +1,2 % reaktion, 8 av 9 år) |
| Insider 60 | Samma köp, säljer 60 dagar efter rapporten | Lönar det sig att hålla kvar pengarna i stället för att vänta i kassa? |
| Insider 30 + index | Som Insider 30, men pengar som inte används ligger i en indexfond (OMXSPI + 3 % utdelning − 0,2 % avgift). Fondandelar säljs vid köp och köps tillbaka vid sälj | Index som kärna och guldstjärnorna som tillägg (indexprovet: +224,8 % mot fonden +144,8 % 2018–2026) |

B, C och Momentum + kvalitet behöver nyckeltal från senaste veckan. Saknas de väntar strategin i stället för att handla på gammal data. Saknar en enskild aktie poäng tas den inte bort i B och räknas som medel (50) i C och Momentum + kvalitet. Slumpportföljens lottning bestäms av strategi och datum, så en omkörning ger samma lottning.

**Så läser du resultatet.** Med åtta strategier kommer någon att se bäst ut av ren tur, särskilt de första månaderna. Jämför därför alltid med Slumpportföljen: en strategi som inte ligger tydligt och stabilt över den har inte visat något. Tumregel: döm inget förrän efter minst 6 månader, och lita mer på en strategi som ligger före hela tiden än på en som fick ett enstaka lyft.

**Starta nu** i stället för att vänta till lördag (startar på den senaste veckorapporten):

```bash
cd ~/screener && ./venv/bin/python strategier.py
./venv/bin/python strategier.py --status   # visa ställningen utan att köra
./venv/bin/python strategier.py --dagligt  # daglig kontroll för Daglig stopp (körs av cron)
```

En strategi börjar på den rapport som finns när den startas – historiken spelas inte upp i efterhand, eftersom det vore ett backtest och inte ett framåttest. Om veckokörningen missas en lördag kör boten ikapp de rapporter den missat nästa gång, i datumordning.

**Lägga till en strategi senare:** lägg till den i `STRATEGIER` i `strategier.py`. Enkla varianter (antal innehav, köpgräns, säljgräns, stopp, urvalsregler, daglig kontroll, rytm) görs bara med inställningarna i `STANDARD`. En ny rangordning behöver också en rad i `rangordna()`. Den startar vid nästa körning och syns automatiskt i fliken. Ändra aldrig en strategi som redan körs – lägg i stället till en ny version (t.ex. "Momentum v2"), annars blandas två strategier i samma resultat.

## Backtest: hur hade det gått tidigare?

`backtest.py` spelar upp strategierna bakåt i tiden med exakt samma kod som låtsasportföljerna. Varje lördag i perioden räknas veckorapportens topplista fram med bara de kurser som fanns då, och boten fattar sina beslut. Daglig stopp kontrolleras varje vardag. Courtage, spread och utdelningar räknas som i låtsasportföljerna.

```bash
cd ~/screener
./venv/bin/python backtest.py                # senaste 6 månaderna (ett par minuter)
./venv/bin/python backtest.py --manader 12   # senaste året
./venv/bin/python backtest.py --manader 36   # senaste 3 åren (ca 10 minuter)
```

Första körningen per dag hämtar 5 års kurser och omsättning för alla aktier (några minuter). Resten av dagen återanvänds de. Resultatet visas på webbsidan under **Strategier → Backtest**, med en flik per period du kört, och skrivs också ut i terminalen. Körs samma period igen skrivs den över.

**Insiderstrategierna** testas för sig, så långt bakåt som insynsdatan räcker (sedan 2018), med insideranalysens 10-årskurser:

```bash
./venv/bin/python backtest.py --insider      # Insider 30 och Insider 60 sedan 2018 (några minuter)
```

Varje lördag används bara insynsaffärer som var publicerade senast torsdagen innan, och rapportdatumen från `rapporter/historik.csv` (svenska bolag publicerar sin finansiella kalender i förväg). Resultatet hamnar i `backtest/insider_<n>m/`.

**Bara prisbaserade strategier kan testas bakåt:** Momentum v1, Topp 10, Utan urvalsregler, Daglig stopp, Månadsvis, Kvartalsvis och Slumpportfölj. B, C och Momentum + kvalitet behöver nyckeltalen som de såg ut då, och de sparas först sedan oktober 2026. Med dagens nyckeltal skulle testet veta saker som ingen visste då.

**Läs resultatet med försiktighet:**

- **Överlevnadsfel:** tickerlistan innehåller bara bolag som är noterade idag. Bolag som gått i konkurs eller avnoterats under perioden saknas, så alla strategier ser något bättre ut än de hade varit – mer ju längre period.
- **En period är ett utfall.** Kör flera längder. En strategi som slår slumpportföljen i alla perioder är mer trovärdig än en som vinner stort i en.
- **Största nedgång** visar hur ont det hade gjort på vägen – viktigt för om du hade orkat följa strategin.
- **Ändra inte strategierna efter backtestet** och kör om tills det ser bra ut. Då anpassar du strategin efter historiken, och den slutar fungera framåt. Backtestet är ett komplement – framåttestet i fliken Strategier är det som avgör.

## Insamling: insynsaffärer, blankning och rapportdatum

`insamling.py` samlar in tre källor som ska analyseras senare (rapporteffekter, insiderköp, blankning). Inget av det påverkar rapporten, säljreglerna eller strategierna ännu.

| Källa | Vad | Hur ofta |
|---|---|---|
| Insynsregistret (Finansinspektionen) | Alla köp och försäljningar av personer i ledande ställning: vem, befattning, köp/sälj, antal, pris, datum | Historik sedan juli 2016 med `--historik`, sedan de två senaste månaderna varje dag |
| Blankningsregistret (Finansinspektionen) | Total blankning per bolag i procent och datum för senaste position, från tabellen på FI:s sida | Varje vardag. Bara nya och ändrade positioner läggs till i `andringar.csv` |
| Yahoo | Rapportdatum, analytikernas förväntade vinst per aktie, verklig vinst och överraskning i procent | En gång i veckan. Bara det som är nytt eller ändrat läggs till i `andringar.csv`, så filerna växer långsamt |

**Blankningen är den viktigaste att samla:** FI visar bara dagens läge, så en dag som inte sparas är borta. Insynsregistret har historik och kan hämtas om – månader som saknas (t.ex. efter ett tillfälligt fel hos FI) hämtas automatiskt vid nästa körning.

```bash
cd ~/screener
./venv/bin/pip install openpyxl           # för att kunna läsa FI:s Excelfiler senare
./venv/bin/python insamling.py --historik # första gången: insyn sedan 2016 (~120 månader, ca 5 min) och 10 års rapporthistorik
./venv/bin/python insamling.py            # det cron kör varje vardag
```

### Insiderhandel och blankning i rapporten

`signaler.py` kopplar datan till våra aktier och visar den som två **informationskolumner** i veckorapporten. De påverkar inte poängen, rankningen eller reglerna:

| Kolumn | Vad den visar |
|---|---|
| **Blankning** | Total blankning enligt FI, t.ex. `12,5 % ↑2,5` = 12,5 % av aktierna är blankade, upp 2,5 procentenheter på 30 dagar. Tom = under 0,1 % |
| **Insider 90 d** | Nettoköp av personer i ledande ställning de senaste 90 dagarna i miljoner kronor, med antal köpare inom parentes, t.ex. `+1,2 M (3)` |

Aktiesidan har dessutom rutan *Insiderhandel och blankning* med alla insideraffärer det senaste året.

- **Kopplingen:** insynsaffärer kopplas via aktiens ISIN (finns i `tickers_se.csv` från `uppdatera_tickers.py`). Blankningen anges bara med bolagets LEI-kod. Kopplingen LEI → bolag lärs från insynsdatan och, för resten, på bolagsnamn.
- **Bara riktiga köp och försäljningar räknas:** aktier, Förvärv/Avyttring, status Aktuell. Tilldelningar i aktieprogram och korrigerade anmälningar räknas inte.
- Både insynsregistret och blankningsregistret är offentliga. Att använda dem som underlag för egna affärer är lagligt.

Varje rad i utskriften visar en källa. `FEL` på en källa stoppar inte de andra. Hittar skriptet inte tabellen på FI:s sida står det i utskriften – då har FI ändrat sidan och `tolka_blankningstabell()` behöver justeras.

## Rapportanalys: hur beter sig aktier runt sina rapporter?

`rapportanalys.py` är en händelsestudie. För varje rapport de senaste fem åren mäts aktiens avkastning **mot marknaden** (snittet av alla aktier i listan, samma utdelningsjusterade kurser) i fönster runt rapportdagen. Den ändrar inga regler eller strategier – den visar vad som är värt att testa.

```bash
./venv/bin/python rapportanalys.py      # ett par minuter; hämtar 5 års kurser om backtest/data inte är från idag
```

| Fönster (dag 0 = rapportdagen) | Mäter |
|---|---|
| −20 → −1 | Uppgång inför rapporten |
| −1 → +1 | Reaktionen på rapporten |
| +1 → +60 | Driften efteråt |
| +1 → 5 dagar före nästa rapport | "Köp efter bra rapport, sälj före nästa" |
| Omsättning −5 → −1 mot normalt | Ovanlig omsättning före rapporten |

Rapporterna delas i fem lika stora grupper efter EPS-överraskningen och efter kursreaktionen, och varje grupps drift visas – även år för år och efter kostnad (0,7 % per affär). Resultatet sparas i `analys/rapportanalys_DATUM.html` (öppna från Windows) och `.md`, och varje rapport med sina mått i `analys/rapporthandelser.csv`.

Rapporter som Yahoo listar två gånger inom 20 dagar slås ihop. Tabellen *Täckning* visar hur många rapporter varje år som har data för varje mått.

## Språk: svenska eller engelska

Webbsidan är på svenska som standard. Knappen **EN** uppe till höger (bredvid Data) byter till engelska, och **SV** byter tillbaka. Valet sparas i webbläsaren i ett år, så telefon och dator kan ha olika språk.

Översättningen görs på den färdiga sidan precis innan den skickas (`sprak.py`), med ordlistan i `oversattning.py`. Därför blir också veckorapporten, strategiernas loggar och graferna engelska, utan att mallarna i `app.py` ändrats. Text som saknas i ordlistan visas på svenska. För att lista saknade texter, starta webben med `SCREENER_SPRAK_LOGG=1`. De skrivs då till `.saknade_oversattningar.txt` i datamappen. Lägg till dem i `oversattning.py` och starta om `screener-web`.

## Insider ML: kan en modell sortera bort de insidersignaler som inte fungerar?

`insiderml.py` tar varje signal som Insider 30 hade fått sedan 2018 och tränar en liten modell (scikit-learn, körs på vanlig processor på några minuter) som uppskattar om aktien slår marknaden efter kostnad fram till säljdagen. Testet är walk-forward per år: modellen tränas bara på signaler vars facit var känt före testårets början. Ramar och fyra krav (K1–K4) är bestämda i förväg och står överst i filen. Klaras alla blir modellen en kandidat till strategin *Insider ML v1*, annars behålls Insider 30.

```bash
./venv/bin/pip install scikit-learn                              # en gång
./venv/bin/python insiderml.py --utmapp /srv/storage/aktiedata   # några minuter
```

Resultat i `analys/insiderml_DATUM.html` och `.md`, och varje signal med egenskaper och modellens bedömning i `analys/insiderml_signaler.csv`.

På webbsidan finns körningen under **Strategier → Backtest → Insider ML** med tre portföljer: Insider 30 under samma period, Insider ML (bara godkända signaler) och ett slumpfilter. Varje köp i Insider ML visar modellens sannolikhet, gränsen och de två egenskaper som drog mest för och emot. Längst ned på Insider ML-sidan finns tabellen **Modellens bedömningar**: varje signal år för år, godkänd eller inte, med skälen och det verkliga utfallet. De tre portföljerna (`strategier.VISNING`) finns bara i backtest och handlar aldrig framåt.

**Modellen i veckorapporten (information):** efter körningen tränas modellen på alla signaler med känt facit och sparas i `analys/insiderml_modell.pkl`. Guldrutan visar då kolumnerna *Modellen* (sannolikhet, ✓ över gränsen) och *Modellens skäl* för veckans insidersignaler. Bedömningarna loggas i `analys/insiderml_live.csv`, så att modellen kan utvärderas på signaler den aldrig sett. Den påverkar inga köp. Kör om en gång i månaden så lär den sig av nya signaler:

```
0 7 1 * * cd ~/screener && ./venv/bin/python insiderml.py --utmapp /srv/storage/aktiedata --utan-portfoljer >> /srv/storage/aktiedata/insiderml_logg.txt 2>&1
```

**Storlek utan framtidsinformation (rättat 2026-10-20):** börsvärdet bakåt i tiden räknas med dagens kurs och läcker därför framtida kursutveckling in i backtest. Insiderstrategierna köper därför i ordning efter *nettoköpet i dagars omsättning* (nettoköp / snittomsättning per dag före köpet), och insideranalysens storleksgrupper använder samma mått. Andel av börsvärdet visas fortfarande i veckorapporten som information.

## Överlevnadsfel: hur många insiderköp gällde bolag som inte finns kvar?

Backtesten använder dagens bolagslista, så bolag som försvunnit sedan 2018 (konkurs, uppköp, avnotering) saknas. FI:s insynsregister har alla bolag, och `overlevnad.py` räknar hur stor del av köpvågorna som gällde bolag utanför dagens lista. Bolag utan insynsanmälan de senaste 12 månaderna räknas som troligen försvunna, övriga som andra marknader (First North m.fl.).

```bash
./venv/bin/python overlevnad.py --utmapp /srv/storage/aktiedata
```

## Branschprov: säger branschkollegornas rapporter något om bolagets egen rapport?

`branschprov.py` tar varje rapport och tittar 10 handelsdagar före den: hur reagerade kursen när branschkollegorna (samma Yahoo-bransch, eller sektor om branschen har färre än 5 bolag) rapporterade de senaste 45 dagarna? Rapporterna delas i fem grupper efter kollegornas snittreaktion, och för varje grupp mäts avkastningen mot marknaden om man köpt 10 dagar före rapporten och sålt dagen efter, och hur ofta bolaget slog analytikernas vinstförväntan. Sex krav bestämda i förväg (2026-12-03). Använder samma sparade 10-årskurser som `insideranalys.py --ar 10` och sektor/bransch från senaste nyckeltalsfilen.

```
./venv/bin/python branschprov.py --utmapp /srv/storage/aktiedata
```

Resultat: `analys/branschprov_DATUM.md/.html` och `analys/branschhandelser.csv`.

## Volymprov: går aktier bättre efter en dag med ovanligt hög omsättning?

`volymprov.py` letar upp dagar då en aktie omsatte minst 3 gånger sin normala nivå (medianen de 60 dagarna innan), i aktier med minst 5 MSEK per dag och utan spik de 20 dagarna innan. Köp räknas till stängningen dagen efter (du ser spiken på kvällen) och mäts mot marknaden 5, 20 och 60 handelsdagar senare. Uppdelat efter om kursen steg eller föll på spikdagen (varje affär har både köpare och säljare – kursen visar vem som hade bråttom), spikens storlek, rapportdag eller vanlig dag, aktiens likviditet och år för år. Sex krav bestämda i förväg (2026-12-02); klarar "uppgång på hög omsättning" alla sex är det värt att bygga som strategi. Använder samma sparade 10-årskurser som `insideranalys.py --ar 10`.

```
./venv/bin/python volymprov.py --utmapp /srv/storage/aktiedata
```

Resultat: `analys/volymprov_DATUM.md/.html` och `analys/volymhandelser.csv`.

## Trendprov: Mebane Fabers trendfilter på indexfonden

`trendprov.py` prövar regeln: sista handelsdagen varje månad, ligger index över snittet av de 10 senaste månadernas slutkurser – ha pengarna i indexfonden; ligger det under – i räntefond. Jämförs med att bara äga fonden, så långt bakåt som Yahoo har Stockholmsbörsens index. Visar också grannreglerna 8 och 12 månader, de stora krascherna (IT-kraschen, finanskrisen, corona, 2022) och år för år. Tre krav bestämda i förväg: minst 10 pe mindre största nedgång, högst 1 pe lägre avkastning per år, och att grannreglerna också ger det mindre fallet.

```bash
./venv/bin/python trendprov.py --utmapp /srv/storage/aktiedata
```

## Indexprov: index som kärna, guldstjärnorna som tillägg

`indexprov.py` jämför Insider 30 med samma strategi där oanvända pengar ligger i en indexfond (OMXSPI + 3 % utdelning − 0,2 % avgift per år, ungefär som Avanza Sweden eller LF Sverige Index), bara indexfonden, och blandningar som 80 % fond + 20 % guldstjärnepott. Tre krav bestämda i förväg: slå Insider 30 med kontant kassa, slå fonden totalt, och slå fonden minst 5 av 9 år. Visas också under **Strategier → Backtest → Indexprov**.

```bash
./venv/bin/python indexprov.py --utmapp /srv/storage/aktiedata
```

## Variantprov: ändringar av Insider 30

`variantprov.py` kör Insider 30 och varianter sida vid sida 2018–2026 och prövar varianterna mot krav som bestämts i förväg (slå Insider 30 totalt, i minst 5 av 9 år, och högst 5 procentenheter värre största nedgång). Första provet (2026-10-23): sälj före rapporten om aktien stigit minst 20 % sedan köpet – antingen direkt när +20 % nås, eller bara vid sista veckokörningen före rapporten. Visar också hur många dagar det tar från insideraffär till publicering.

```bash
./venv/bin/python variantprov.py --utmapp /srv/storage/aktiedata
```

## Validering av Insider 30

`validering.py` prövar backtestresultatet mot sex krav som bestämdes i förväg (2026-10-19): slå en kontroll med slumpvisa aktier och samma rapporttiming (Rapport-slump), slå den lika viktade marknaden med utdelningar, slå den i båda halvorna (före och från 2023), slå den utan de 10 bästa affärerna, slå den med köp en vecka senare, och att fyra grannregler (fönster 21–60 och 31–75 dagar, sälj 20 och 40 dagar efter rapport) också slår den. Insider 30 ändras inte av resultatet.

```bash
./venv/bin/python validering.py --utmapp /srv/storage/aktiedata   # 10–20 minuter
```

Resultat i `analys/validering_DATUM.html` och `.md`.

## Insidersignaler i veckorapporten

Överst i veckorapporten finns rutan **★ Insidersignaler denna vecka** (märkt *under validering*). Den visar varje bolag som uppfyller Insider 30:s köpregel just den veckan – också de som inte finns i momentumlistan – med insidernas nettoköp, andel av börsvärdet, antal köpare, rapportdatum och dagar kvar. Grå rader har omsättning under 5 MSEK/dag och köps inte av strategin. Finns aktien i topplistan får raden en guldkant och märket ★ insider, och aktiesidan visar en guldruta. Kolumnen `insider_signal` sparas i `screener_DATUM.csv`. Påverkar inte momentumrankningen.

## Insideranalys: går aktier bättre efter insiderköp?

`insideranalys.py` är samma sorts händelsestudie på FI:s insynsregister. En händelse är första veckan i en köpvåg: insiders har köpt netto den veckan (efter **publiceringsdag**) och bolaget har inte haft en köpvåg de fyra veckorna innan. Köp räknas på stängningskursen första handelsdagen efter veckan, och avkastningen mäts mot marknaden 20, 60 och 120 handelsdagar framåt.

```bash
./venv/bin/python insideranalys.py           # 5 års kurser (samma cache som backtest)
./venv/bin/python insideranalys.py --ar 10   # hämtar 10 års kurser (insyn finns sedan 2016)
```

Köpen delas upp efter storlek i procent av börsvärdet, antal köpare, befattning (vd, ekonomichef, styrelse, övriga), personen själv eller närstående, dagar sedan och till rapport, kluster (minst 3 köpare inom 4 veckor) och år. Försäljningar visas som jämförelse. Resultat i `analys/insideranalys_DATUM.html` och `.md`, och varje händelse i `analys/insiderhandelser.csv`.

## Köra automatiskt varje vecka

Öppna crontab med `crontab -e` och lägg till (lördag kl. 08:00, efter att fredagens kurser är klara):

```
0 8 * * 6 cd ~/screener && ./venv/bin/python screener.py >> /srv/storage/screener/logg.txt 2>&1
30 18 * * 1-5 cd ~/screener && ./venv/bin/python nyckeltal.py >> /srv/storage/screener/nyckeltal_logg.txt 2>&1
45 18 * * 1-5 cd ~/screener && ./venv/bin/python strategier.py --dagligt >> /srv/storage/screener/strategier_logg.txt 2>&1
15 19 * * 1-5 cd ~/screener && ./venv/bin/python insamling.py >> /srv/storage/screener/insamling_logg.txt 2>&1
```

Den andra raden sparar nyckeltalen varje vardag kl. 18:30, en timme efter Stockholmsbörsens stängning.

Den tredje raden är den dagliga kontrollen för strategin *Daglig stopp*. Den hämtar dagens kurser för strategins innehav (bara ett tjugotal aktier, några sekunder) och säljer det som bryter stoppen eller trendreglerna.

Den fjärde raden är insamlingen av insynsaffärer, blankning och rapportdatum (se *Insamling*).

## Anpassa

Alla inställningar ligger i `KONFIG` högst upp i `screener.py`: utmapp, minsta omsättning, vilka trendfilter som gäller, vikten mellan 12- och 6-månadersmomentum, hur många som visas och urvalsreglerna. Ändra en sak i taget så du förstår effekten.

### Urvalsregler (gröna rader och ✓)

Av topplistan markeras de som också klarar:
- **1 mån ≤ +20 %** – inte rusat nyligen, för att undvika att köpa på toppen av en spurt
- **Omsättning ≥ 20 MSEK/dag** – lätt att köpa och sälja
- **Volatilitet ≤ 50 %** – inte för svängig

### Ett aktieslag per bolag

Har ett bolag flera aktieslag (SSAB A och B, SEB A och C) behålls bara det mest likvida, så samma bolag inte tar två platser. Äger du ett av aktieslagen (finns i `innehav.csv`) behålls det i stället. Stäng av med `"ett_aktieslag_per_bolag": False`.

### Hela Stockholmsbörsen

`uppdatera_tickers.py` hämtar alla aktier på Nasdaq Stockholm och skriver om `tickers_se.csv`:

```bash
./venv/bin/python uppdatera_tickers.py                # Large, Mid och Small Cap
./venv/bin/python uppdatera_tickers.py --first-north  # även First North
```

Den gamla listan sparas som `tickers_se.bak.csv`. Preferensaktier, teckningsoptioner och BTA tas bort automatiskt. Kör den någon gång i kvartalet så kommer nya noteringar med och avnoterade bolag försvinner.

Du kan också lägga till aktier för hand i `tickers_se.csv` med Yahoo-formatet `TICKER.ST` (t.ex. `VOLV-B.ST`). Tickers som Yahoo inte hittar listas under "Saknade data" i rapporten.

## Begränsningar att känna till

- **Yahoo Finance är gratis men inofficiellt.** Data kan saknas eller vara fel för enstaka dagar, och biblioteket `yfinance` kan sluta fungera tillfälligt när Yahoo ändrar något. Uppdatera med `./venv/bin/pip install -U yfinance` om hämtningen slutar fungera.
- **Listan avgör resultatet.** Screenern hittar bara bland aktierna i `tickers_se.csv`. Startlistan är främst Large och Mid Cap.
- **Momentum fungerar i perioder, inte alltid.** Strategin har historiskt gett överavkastning i snitt, men kan gå dåligt i månader, särskilt vid snabba vändningar på marknaden.
- **Den säger inget om varför en aktie gått upp.** Kontrollera alltid nyheter och rapporter innan köp – ett bud eller en engångshändelse ger starkt momentum som inte fortsätter.

Nästa steg är att backtesta strategin: hade den slagit index de senaste åren?
