# Nuläge – Stock Screener

Senast uppdaterad 2026-12-19. Läs detta först (efter CLAUDE.md), sedan den kod som berörs. Det senaste läget står i avsnittet "Läget 2026-12-19" längst ned.

## Användaren och miljön
- Pontus, svensktalande, arbetar med nätverksinfrastruktur. Bor i Borås. Investerar via Avanza ISK med långsiktigt pensionsmål.
- Hemmaserver: gammal Medion-laptop med Ubuntu Server, användare `blixt`.
- **Kodmapp:** `~/screener` (= `/home/blixt/screener`). Är git-repot `PontusBlixt/stock-screener`, privat, SSH-nyckel `~/.ssh/sshkey`. Alltid `./venv/bin/python`.
- **Datamapp:** `/srv/storage/aktiedata` (Samba-share, nås från Windows). OBS: koden har standardvärdet `/srv/storage/screener` i `KONFIG["utmapp"]` i screener.py och i screener-web.service. Användarens kopior är ändrade till aktiedata. Ge alltid `sed -i 's#"/srv/storage/screener"#"/srv/storage/aktiedata"#' screener.py && grep '"utmapp"' screener.py` när en ny screener.py levereras. Analysskripten körs med `--utmapp /srv/storage/aktiedata`.
- Webben: systemd-tjänsten `screener-web` (port 8080, waitress). Mobil-PWA via `tailscale serve --bg 8080` (HTTPS, MagicDNS). Telefon: Samsung S22 Ultra.
- Data får aldrig committas. `.gitignore` täcker datafilerna. Gammal data finns kvar i repots historik – medvetet accepterat. Kör `git filter-repo` innan repot någonsin görs publikt.

## Cron (användarens, med aktiedata-sökväg)
```
0 8 * * 6     screener.py            -> logg.txt            (veckorapport + strategiernas beslut)
30 18 * * 1-5 nyckeltal.py           -> nyckeltal_logg.txt  (dagliga nyckeltal, går ej att återskapa)
0 7 1 * *     insiderml.py --utan-portfoljer -> insiderml_logg.txt (föreslagen: ny livemodell varje månad)
45 18 * * 1-5 strategier.py --dagligt -> strategier_logg.txt (Daglig stopp)
15 19 * * 1-5 insamling.py           -> insamling_logg.txt  (insyn, blankning, rapportdatum)
30 9 * * 6    lagesrapport.sh        -> lagesrapport_logg.txt (föreslagen 2026-12-19)
```

## Filerna och vad de gör
| Fil | Roll |
|---|---|
| screener.py | Veckorapport. Hämtar 2 års kurser, mäter momentum 12-1 och 6m, filter (MA200, MA50>MA200, omsättning ≥5 MSEK), rankar på percentil, topp 20, urvalsregler (gröna rader: 1 mån ≤20 %, oms ≥20 MSEK, vol ≤50 %). Ett aktieslag per bolag. Skriver screener_DATUM.csv, rapport .md/.html, kurser.csv. Informationskolumnerna Blankning och Insider 90 d via signaler.berika(). Guldrutan med veckans insidersignaler. Kör strategier.kor_alla() i slutet. Läser ALDRIG nyckeltal. |
| innehav.py | Användarens innehav och säljregler. SÄLJ = under MA200, MA50<MA200 eller −20 % släpande stopp. SÄLJ VID MÅNADSGENOMGÅNG = utanför topp 40. TRIMMA = > max(15 %, 1,5/n). Typer: momentum, kärna, övrigt. Tidsviktad avkastning mot ^OMXSPI (prisindex utan utdelningar). |
| app.py | Flask-webben: rapport, innehav, utveckling, strategier, backtest, sök, aktiesida (graf, omsättning per dag med rapportlinjer och orange toppar > 3 × snitt 20 d, insiderhandel och blankning), arkiv, Avanza-import, status, språkväxling. |
| avanza_import.py | Läser Avanzas transaktions-CSV, FIFO, ISIN→ticker. Ersätter innehav.csv/affarer.csv med backup. |
| nyckeltal.py | Daglig insamling från Yahoo, nyckeltal/DATUM.csv (sektor, bransch m.m.). Rättar valutafel och EV. `poang()` = förregistrerad värderings- och kvalitetspoäng. |
| strategier.py | Pappersportföljer, 100 000 kr, max 20, lika vikt, courtage 0,25 % (min 1 kr), 0,1 % spread. STANDARD, STRATEGIER, VISNING (bara backtest). kor_strategi (de 10 första) och kor_insider (insiderstrategierna, med kassa_i_index och vinst_fore_rapport). |
| backtest.py | Spelar upp strategierna bakåt med samma kod. `--insider` för insiderstrategierna med 10-årskurser. |
| insamling.py | Insyn (FI), blankning (FI), rapportdatum (Yahoo). |
| signaler.py | Kopplar insyn och blankning till bolag, insider_kandidater (Insider 30-regeln), veckans_insidersignaler. PÅVERKAR INGA REGLER utom via strategierna. |
| rapportanalys.py, insideranalys.py | Händelsestudier runt rapporter och insiderköp. |
| validering.py, indexprov.py, variantprov.py, overlevnad.py, trendprov.py, volymprov.py, branschprov.py | Prov med förregistrerade krav (se resultat nedan). |
| insiderml.py | ML på insidersignalerna, walk-forward. Livemodellens bedömning visas i guldrutan som information. |
| sprak.py, oversattning.py | Svenska/engelska på webben. |
| lagesrapport.sh, lagesrapport_prompt.md | Veckans lägesrapport via `claude -p`, bara läsrättigheter. |
| uppdatera_tickers.py | Hela Nasdaq Stockholm till tickers_se.csv med ISIN. |

## Strategierna
momentum_v1, b, c, kvalitet, topp10, utan_urval, daglig_stopp, slump, manad, kvartal (startade 2026-10-17), insider30, insider60 och insider30_index (framåttest från 2026-10-24). B, C och kvalitet kräver nyckeltal och kan inte backtestas.

## Viktiga resultat och beslut (okt 2026)
- **Momentum:** ingen prisbaserad strategi har slagit index (36 mån: slump +53,8 %, index +49,8 %, Momentum v1 +43 %). Rankningen tillför inget utöver trendfilter och säljregler.
- **Rapportanalys:** ingen rapportpremie. "Köp efter bra rapport" ger inget. Sämsta femtedelen efter EPS-miss fortsätter ned (−2,7 % före kostnad, 5 av 6 år) – möjligt filter. Att köpa efter stark kursreaktion fungerar inte.
- **Insideranalys** (10 år, 6 541 köpvågor): insiderköp i allmänhet ger ingen fördel. Antal köpare, kluster, befattning och storlek betyder lite. **Köp 31–60 dagar före rapport håller:** +1,7 % mot marknaden på 60 d (t 3,3), slog marknaden efter kostnad 8 av 9 år, nästa rapports reaktion +1,19 % (t 4,1). Hypotesen var Pontus egen och formulerades före analysen.
- **Insider 30:** köp när insiders köpt netto (publicerat fredag–torsdag, första veckan i en köpvåg), nästa rapport 31–60 dagar bort, omsättning ≥ 5 MSEK/dag. Ordning efter nettoköp i dagars omsättning (börsvärde bakåt läckte framtida kurs – rättat 2026-10-20). Sälj första veckokörningen ≥ 30 dagar efter rapporten. Inga stopp- eller trendregler.
- **Backtest 2018-11 – 2026-10:** Insider 30 +164,4 % (efter läckrättelsen), Insider 60 sämre (effekten är slut efter rapporten).
- **Validering:** 5 av 6 krav. Kontrollen Rapport-slump +48,8 % – försprånget kommer från insiderköpen. Faller på "båda halvorna": före 2023 +54,5 % mot marknaden +68,3 %. Släpar i starka småbolagsår (2019, 2021), vinner i svaga och tydligt 2024–2026. Guldrutan märkt "under validering" – framåttestet avgör.
- **Insider ML:** 3 av 4 krav, inte antagen. Modellen sorterar något rätt, men även underkända signaler var lönsamma. Visas som information i guldrutan och loggas i analys/insiderml_live.csv.
- **Överlevnadsfel:** litet på huvudlistan (avnoteringar 2–5 % per år, nästan alla uppköp med premie).
- **Indexprov: 3 av 3 krav.** Insider 30 + index (kassan i indexfond) +224,8 % (15,9 %/år) mot indexfonden +144,8 % (11,9 %/år), slog fonden 6 av 9 år, största nedgång −35,9 % mot fondens −34,5 %.
- **Variantprov:** sälja före rapport vid +20 % var klart sämre (+114,8 % / +125,6 % mot +164,4 %). Låt vinnarna löpa. Fördröjning affär → publicering hos FI: median 1 dag.
- Realistisk förväntan på hela upplägget: planera för 6–7 %/år, räkna med ungefär 8–11 %.
- Att använda FI:s offentliga insyns- och blankningsdata är lagligt.

## Pontus upplägg (beslutat 2026-10-23 – 10-26)
- Kärna: Avanza Sweden (A, ackumulerande, ~0,17 %), köpt 2026-10-26.
- Varje guldstjärna köps med 1/20 av hela innehavet och säljs enligt Insider 30-regeln.
- Momentumaktierna säljs när säljreglerna säger till och ersätts inte. Pappersportföljerna fortsätter.

## Regler för arbetet
- Ändra aldrig en strategi som körs – lägg till en ny version.
- Krav bestäms före varje test och ändras inte efteråt. Kör inte om med nya inställningar för att få bättre resultat.
- Ordning för ny data: analys → strategi av det som tydligt fungerar (ordnad effekt, median, de flesta år efter kostnad) → backtest → framåttest.
- Varje ändrad fil skickas till Pontus och sparas i claude.ai-projektet (när arbetet sker där).

## Insamlad data
- Nyckeltal: dagligen sedan 2026-10-13.
- Rapporter: ca 10 000 rader för 344 av 399 aktier, sedan 2004 (tätt sedan 2014), inklusive kommande datum.
- Insyn: månadsfiler sedan 2016-07.
- Blankning: dagliga ändringar sedan 2026-10-19.
- 10 års kurser och volym: analys/kurser_10y.csv, volym_10y.csv (hämtas om efter 30 dagar).

## Läget 2026-12-19 (tillägg sedan oktober)

### Resultat av nya prov (alla med krav bestämda före körningen)
- **Volymprov** (`volymprov.py`, 2026-12-02): köpa dagen efter en dag med minst 3 × normal omsättning. 3 658 spikar med uppgång 2017–2026: −0,3 % mot marknaden på 20 dagar, −1,0 % efter kostnad, 0 av 6 krav. Nedgångsspikar exakt samma. Uppgången sker PÅ spikdagen (+4,9 %) och 20 dagar före (+6,7 %) – sedan inget kvar. De orange staplarna i webbens omsättningsgraf (> 3 × snittet 20 dagar innan) är i stort sett samma spikar. Avfärdat.
- **Branschprov** (`branschprov.py`, 2026-12-03): kollegornas kursreaktion på sina rapporter (samma Yahoo-bransch, annars sektor) som ledtråd 10 dagar före bolagets egen rapport. 984 rapporter med minst 2 kollegor: ingen ordning mellan femtedelarna, andelen som slog EPS 47–56 % i alla, 2 av 6 krav. För få riktiga branschkollegor på Stockholmsbörsen. Avfärdat.
- **Trendprov** (`trendprov.py`): byggt, inte tolkat på riktig data.

### Första riktiga Insider 30-köpen (vecka 49, lördagskörningen 2026-12-05)
- Securitas B: insiders netto 1,9 MSEK (11 affärer, bl.a. vd Magnus Ahlqvist 770 885 kr 2026-11-26), rapport 2027-01-27.
- BHG: netto 1,0 MSEK (vice vd), rapport 2027-01-27.
- JM: netto 0,1 MSEK (närstående till styrelseledamot), rapport 2027-02-03.
- Kontrollerade mot FI och bolagens kalendrar – alla uppfyller regeln. Pontus köpte med 1/20 av hela innehavet per aktie.
- Säljdag enligt regeln: Securitas och BHG ca 2027-02-27, JM ca 2027-03-06.
- 2026-12-18: JM +15 % sedan köp, Pontus orolig. Svar: behåll – variantprovet visade att sälja före rapport vid uppgång var sämre.
- Pontus frågade om blankning och minsta nettobelopp: ingen hänsyn nu (Insider 30 testades utan). Kan prövas senare som ny variant med förregistrerade krav.

### Lägesrapport med Claude Code (2026-12-19)
- `lagesrapport.sh` + `lagesrapport_prompt.md`: kör `claude -p` i datamappen med bara läsrättigheter (`--permission-mode dontAsk --allowedTools "Read,Glob,Grep" --permission-prompts none`). Skriptet sparar svaret i `<datamapp>/lagesrapport/ÅÅÅÅ-MM-DD.md`, fel i `lagesrapport/logg.txt`.
- Innehåll: att göra enligt reglerna, Insider 30-innehav med säljdag, momentumbeslut, veckans guldstjärnor, avvikelser, pappersportföljen Insider 30 + index. Inga råd utöver reglerna.
- Tänkt cron: `30 9 * * 6 /home/blixt/screener/lagesrapport.sh >> /srv/storage/aktiedata/lagesrapport_logg.txt 2>&1`.
- `claude -p` inloggad med abonnemanget drar från abonnemangets gränser (supportartikeln, uppdatering 2026-10-07). Inloggningen går ut – kontrollera med `claude auth status --text`.
- `CLAUDE.md` i repot ger Claude Code bakgrunden; den här filen ligger i `docs/nulage.md`.

### Öppna idéer (utöver listan ovan)
- Insamling av pressmeddelanden (MFN/Cision) med publiceringstid, sortering och sifferutdrag med lokal AI (7–14B på 4070 Ti), händelsestudie efter ~6 månader. Se upp för att en modell som tränats på äldre text kan "minnas" facit.
- Substansrabatt i investmentbolag (kräver historiska substansvärden).
- Blankning som filter, minsta nettoköp – som nya varianter med förregistrerade krav.
- Utvärdera framåttestet (insider30, insider60, insider30_index, insiderml_live.csv) efter ~6 månader, alltså runt april 2027.
