# Stock Screener – instruktioner för Claude Code

Läs den här filen och sedan `docs/nulage.md` (hela historiken och alla resultat) innan du gör något.

## Användaren
- Pontus. Skriv alltid på svenska. Nätverksanalytiker, inte programmerare – förklara enkelt, ge färdiga kommandon.
- Sparar långsiktigt till pension i en ISK hos Avanza.

## Miljön
- Hemmaserver: gammal Medion-laptop med Ubuntu Server, användare `blixt`.
- Kod: `~/screener` (privat repo PontusBlixt/stock-screener). Kör alltid Python med `./venv/bin/python`.
- Data: `/srv/storage/aktiedata`. Koden har standardvärdet `/srv/storage/screener` i `KONFIG["utmapp"]` i
  screener.py och i screener-web.service. På servern ska det vara aktiedata. Analysskript körs med
  `--utmapp /srv/storage/aktiedata`.
- Webben: systemd-tjänsten `screener-web` (port 8080), mobil-PWA via Tailscale.

## Fasta regler (bryt aldrig)
1. Ändra aldrig en strategi som körs – lägg till en ny version i stället.
2. Krav bestäms och skrivs ned INNAN ett test körs, och ändras inte efter att resultatet setts.
   Kör inte om ett test med nya inställningar för att resultatet ska bli bättre.
3. Committa aldrig data. `.gitignore` täcker datafilerna. Repot ska vara privat.
4. Ny data går i ordningen: analys → strategi av det som tydligt fungerar → backtest → framåttest.
5. Pontus beslutar om köp och sälj. Lägesrapporter och analyser är information, inte råd.

## Pontus upplägg (beslutat okt–dec 2026)
- Kärna: indexfonden Avanza Sweden (A, ackumulerande), köpt 2026-10-26.
- Insider 30: varje guldstjärna i veckorapporten köps med 1/20 av HELA innehavet. Säljs vid första
  lördagskörningen minst 30 dagar efter första rapporten efter köpet. Inga stopp- eller trendregler,
  ingen hänsyn till blankning eller kursrörelse före rapporten (testat: sälja tidigt vid +20 % var sämre).
- Momentumaktierna säljs när säljreglerna säger till och ersätts inte.
- Första riktiga köpen (vecka 49, dec 2026): Securitas B och BHG (rapport 2027-01-27), JM (rapport 2027-02-03).

## Senaste läget (2026-12-19) – utöver docs/nulage.md
- Validering Insider 30: 5 av 6 krav (faller på "båda halvorna"). Insider 30 + index klarade indexprovet 3 av 3.
  Framåttest av insider30, insider60 och insider30_index sedan 2026-10-24.
- Avfärdade idéer (testade med förbestämda krav): Insider ML som filter (3/4), sälj före rapport vid +20 %,
  köp efter omsättningsspik (volymprov.py, 0/6 – uppgången sker på själva spikdagen), branschkollegornas
  rapporter som ledtråd (branschprov.py, 2/6 – för få riktiga kollegor på Stockholmsbörsen).
- trendprov.py (Fabers 10-månadersregel på indexfonden) är byggd men resultatet inte tolkat.
- Lägesrapport: `lagesrapport.sh` + `lagesrapport_prompt.md` kör `claude -p` (bara läsrättigheter) och
  sparar i `/srv/storage/aktiedata/lagesrapport/`. Tänkt i cron lördag 09:30.
- Öppna idéer: insamling av pressmeddelanden för analys med lokal AI (börja samla, testa om ~6 mån),
  blankning som filter, minsta nettoköp som variant (förregistrera först), dual momentum, Börsdata om
  historiska nyckeltal behövs, utvärdera framåttestet efter ~6 månader.

## Arbetssätt
- Läs koden innan du ändrar den. Testa med `--demo` där det finns.
- Uppdatera README.md och docs/nulage.md när något nytt byggs eller ett resultat kommer.
- Committa och pusha bara när Pontus ber om det.
