#!/usr/bin/env python3
"""
Volymprov – går aktier bättre efter en dag med ovanligt hög omsättning?
=======================================================================

Idén (Pontus, 2026-12-02): på screenern ser det ut som att aktier som plötsligt handlas i stora belopp
ofta fortsätter upp efteråt, även när det inte är insiders som köper.

Det finns stöd för idén i forskningen ("high-volume return premium", Gervais, Kaniel & Mingelgrin 2001):
aktier med ovanligt hög volym tenderar att gå bättre än marknaden veckorna efter. Men det kan också vara
rapportdagar i förklädnad, eller bara gälla småbolag som inte går att handla i. Det här testet mäter det.

OBS om "stora köp": varje affär har en köpare OCH en säljare, så hög omsättning är lika mycket försäljning
som köp. Det som avslöjar vem som hade bråttom är kursen: steg den på hög omsättning var köparna ivrigast,
föll den var säljarna det. Därför delas händelserna upp efter dagens kursrörelse.

Händelse (samma regler för alla aktier, inget som krävde framtida data):
  Omsättning   = stängningskurs × antal aktier den dagen
  Normal nivå  = MEDIAN av omsättningen de 60 handelsdagarna innan (dagen själv räknas inte)
  Spik         = dagens omsättning minst 3 × normal nivå
  Likviditet   = snittomsättning de 20 dagarna innan minst 5 MSEK (samma gräns som insiderstrategierna)
  Första spiken = ingen spik i samma aktie de 20 handelsdagarna innan (annars räknas samma nyhet flera gånger)
  Köp          = stängningskursen DAGEN EFTER spiken (du ser den på screenern på kvällen och köper dagen efter)
  Mått         = avkastning mot marknaden (lika viktat snitt, som rapportanalys/insideranalys)
                 5, 20 och 60 handelsdagar efter köpet

KRAV (bestämda 2026-12-02, INNAN första körningen på riktig data – ändras inte efteråt)
Huvudhypotesen: "uppgång på hög omsättning" = spik ≥ 3 × normal OCH kursen steg under spikdagen.
För att det ska vara värt att bygga en strategi med framåttest ska ALLA sex hålla:
  1. +20 d mot marknaden i snitt över 0, med t-värde minst 2 räknat på månadssnitt
     (händelser samma vecka rör sig tillsammans – månadssnitt ger ett ärligare t-värde).
  2. +20 d efter kostnad (0,7 % tur och retur: courtage + spread) fortfarande över 0.
  3. Positivt snitt (+20 d) minst 70 % av åren.
  4. Positivt snitt (+20 d) i båda halvorna av perioden.
  5. Grannarna 2 × och 5 × normal omsättning också positiva efter kostnad (inte en lyckad inställning).
  6. Spikar som INTE ligger vid en rapport fortfarande positiva efter kostnad (mäts de år rapportdatumen
     täcker minst 70 % av bolagen) – annars är det bara den kända rapporteffekten under ett annat namn.

Data
  analys/kurser_10y.csv, volym_10y.csv   samma 10 års kurser som insideranalys --ar 10 (hämtas bara om
                                         de saknas eller är äldre än 30 dagar, --ny tvingar fram ny hämtning)
  --ar 5                                 backtestets 5 års kurser i stället
  rapporter/historik.csv                 rapportdatum (för krav 6)

Resultat
  <utmapp>/analys/volymprov_ÅÅÅÅ-MM-DD.md och .html
  <utmapp>/analys/volymhandelser.csv     varje händelse med sina mått

Begränsningar
  - Överlevnadsfel: bara bolag som är noterade idag (mätt tidigare: litet, mest uppköp).
  - Kurserna är justerade för utdelningar, så äldre omsättning blir något för låg. Det påverkar kvoten
    knappt eftersom den jämför med de 60 dagarna närmast innan.
  - Inget här påverkar rapporten, strategierna eller reglerna.

Körning:
  ./venv/bin/python volymprov.py --utmapp /srv/storage/aktiedata
  ./venv/bin/python volymprov.py --demo        (påhittad data utan inbyggd effekt – bara för att testa koden)
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import insideranalys as ia
import rapportanalys as ra
import screener as sc

MAPP = Path(__file__).resolve().parent
KOSTNAD = ra.KOSTNAD_TUR_RETUR      # 0,7 % tur och retur
TROSKEL = 3.0                       # huvudhypotesen: minst 3 × normal omsättning
GRANNAR = (2.0, 5.0)
BAS_DAGAR = 60                      # normal nivå = median av de 60 dagarna innan
LIKV_DAGAR = 20
MIN_OMS = 5e6                       # 5 MSEK per dag i snitt
SPARR = 20                          # handelsdagar utan spik innan en ny händelse räknas
HORISONTER = (5, 20, 60)
RAPPORT_DAGAR = 3                   # spik inom ±3 kalenderdagar från ett rapportdatum = "vid rapport"
MIN_TACKNING = 0.7                  # år där rapportdatumen täcker minst 70 % av bolagen
MIN_ANDEL_AR = 0.7                  # krav 3


# ---------------------------------------------------------------------------
# HÄNDELSER
# ---------------------------------------------------------------------------
def demo_data(tickers: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Påhittade kurser med slumpvisa volymspikar. Spikarna har INGEN koppling till kursen efteråt,
    så ett korrekt test ska visa ungefär noll."""
    d = sc.demodata(tickers + [ia.ih.JAMFORELSEINDEX])
    kurser = pd.DataFrame({t: x["Close"] for t, x in d.items()})
    volym = pd.DataFrame({t: x["Volume"] for t, x in d.items()})
    rng = np.random.default_rng(11)
    brus = np.exp(rng.normal(0, 0.4, volym.shape))
    spik = np.where(rng.random(volym.shape) < 0.01, rng.uniform(2, 8, volym.shape), 1.0)
    return kurser, volym * brus * spik


def bygg(kurser: pd.DataFrame, volym: pd.DataFrame, bolag_ticker: dict) -> dict:
    """Allt som behövs per aktie och dag, en gång. Inget värde använder data efter dagen."""
    tick = [t for t in bolag_ticker.values() if t in volym.columns and t in kurser.columns]
    k = kurser[tick].sort_index().ffill(limit=5)
    v = volym[tick].reindex(k.index)
    oms = (k * v).where(v > 0)
    bas = oms.shift(1).rolling(BAS_DAGAR, min_periods=40).median()
    likv = oms.shift(1).rolling(LIKV_DAGAR, min_periods=15).mean()
    r = k.pct_change(fill_method=None)
    return {"k": k, "kvot": oms / bas, "likv": likv, "r": r, "m": ra.marknad(kurser).reindex(k.index).ffill()}


def handelser(b: dict, troskel: float) -> pd.DataFrame:
    k, kvot, likv, r, m = b["k"], b["kvot"], b["likv"], b["r"], b["m"]
    spik = (kvot >= troskel) & (likv >= MIN_OMS) & (r.abs() < 0.5)
    tidigare = spik.astype(float).shift(1).rolling(SPARR, min_periods=1).max().fillna(0).astype(bool)
    hand = spik & ~tidigare
    rad, kol = np.nonzero(hand.to_numpy())
    if len(rad) == 0:
        return pd.DataFrame()
    P, M = k.to_numpy(), m.to_numpy()
    n = len(P)
    e = rad + 1                                   # köp dagen efter spiken
    ok = e < n
    rad, kol, e = rad[ok], kol[ok], e[ok]
    pe, me = P[e, kol], M[e]

    def mot_marknad(fran, till, p_fran, m_fran):
        g = (till >= 0) & (till < n)
        pt = np.where(g, P[np.clip(till, 0, n - 1), kol], np.nan)
        mt = np.where(g, M[np.clip(till, 0, n - 1)], np.nan)
        with np.errstate(invalid="ignore", divide="ignore"):
            return (pt / p_fran - 1) - (mt / m_fran - 1)

    df = pd.DataFrame({
        "datum": k.index[rad], "ticker": np.array(k.columns)[kol],
        "kvot": kvot.to_numpy()[rad, kol], "likv": likv.to_numpy()[rad, kol],
        "dag": r.to_numpy()[rad, kol],
    })
    df["dag_mot_marknad"] = df["dag"] - (M[rad] / M[rad - 1] - 1)
    p0 = P[rad, kol]
    with np.errstate(invalid="ignore", divide="ignore"):
        pf = np.where(rad >= 20, P[np.clip(rad - 20, 0, n - 1), kol], np.nan)
        mf = np.where(rad >= 20, M[np.clip(rad - 20, 0, n - 1)], np.nan)
        df["fore20"] = (p0 / pf - 1) - (M[rad] / mf - 1)
        df["vantdag"] = (pe / p0 - 1) - (me / M[rad] - 1)    # vad som hände medan man väntade en dag
    for h in HORISONTER:
        df[f"h{h}"] = mot_marknad(e, e + h, pe, me)
    df["ar"] = df["datum"].dt.year
    df["bolag"] = df["ticker"].map(sc.bolagsnyckel)
    return df[np.isfinite(df["kvot"])].reset_index(drop=True)


def markera_rapport(df: pd.DataFrame, rapporter: dict[str, np.ndarray]) -> tuple[pd.DataFrame, set]:
    """Om spiken ligger inom ±3 dagar från ett rapportdatum, och vilka år rapportdatumen täcker bolagen."""
    nara = np.zeros(len(df), dtype=bool)
    dagar = df["datum"].to_numpy(dtype="datetime64[D]")
    for i, (bolag, d) in enumerate(zip(df["bolag"], dagar)):
        rd = rapporter.get(bolag)
        if rd is not None and len(rd):
            j = np.searchsorted(rd, d)
            for x in (j - 1, j):
                if 0 <= x < len(rd) and abs(int((d - rd[x]).astype(int))) <= RAPPORT_DAGAR:
                    nara[i] = True
    df = df.assign(vid_rapport=nara)
    tackta = set()
    for ar, g in df.groupby("ar"):
        bolag = g["bolag"].unique()
        med = sum(1 for bo in bolag if bo in rapporter and any(pd.Timestamp(x).year == ar for x in rapporter[bo]))
        if len(bolag) and med / len(bolag) >= MIN_TACKNING:
            tackta.add(ar)
    return df, tackta


# ---------------------------------------------------------------------------
# STATISTIK
# ---------------------------------------------------------------------------
def kapa(x) -> pd.Series:
    return ia.kapa(pd.Series(x, dtype=float))


def manads_t(g: pd.DataFrame, kol: str = "h20") -> tuple[float, int]:
    """t-värde på månadssnitt: händelser i samma månad räknas som EN observation."""
    x = g.assign(v=kapa(g[kol])).dropna(subset=["v"])
    if x.empty:
        return np.nan, 0
    s = x.groupby(x["datum"].dt.to_period("M"))["v"].mean()
    if len(s) < 6 or s.std() == 0:
        return np.nan, len(s)
    return s.mean() / (s.std() / np.sqrt(len(s))), len(s)


def snitt(x) -> float:
    x = kapa(x).dropna()
    return x.mean() if len(x) else np.nan


RUBRIK = ["", "Antal", "Dagen", "20 d före", "Väntedagen", "+5 d", "+20 d", "+60 d",
          "Median +20 d", "Andel upp", "+20 d efter kostnad", "t (månad)"]


def rad_for(namn: str, g: pd.DataFrame) -> list[str]:
    p = ra.p
    if len(g) < 10:
        return [namn, str(len(g))] + ["–"] * (len(RUBRIK) - 2)
    x20 = kapa(g["h20"]).dropna()
    t, _ = manads_t(g)
    return [namn, str(len(g)), p(snitt(g["dag"])), p(snitt(g["fore20"])), p(snitt(g["vantdag"])),
            p(snitt(g["h5"])), p(x20.mean()), p(snitt(g["h60"])), p(x20.median()),
            p((x20 > 0).mean(), 0, False), p(x20.mean() - KOSTNAD), f"{t:.1f}" if np.isfinite(t) else "–"]


def rorelse(dag: float) -> str:
    if dag > 0.05:
        return "Upp mer än 5 %"
    if dag > 0:
        return "Upp 0–5 %"
    if dag > -0.05:
        return "Ned 0–5 %"
    return "Ned mer än 5 %"


# ---------------------------------------------------------------------------
# RAPPORT
# ---------------------------------------------------------------------------
def skriv(alla: dict[float, pd.DataFrame], tackta: set, utmapp: Path, demo: bool) -> tuple[Path, str]:
    df = alla[TROSKEL]
    upp, ned = df[df["dag"] > 0], df[df["dag"] < 0]
    p, tabell = ra.p, ra.tabell
    idag = dt.date.today().isoformat()
    ar = sorted(df["ar"].unique())
    mitt = ar[len(ar) // 2] if ar else 0
    rader = []
    rader.append(f"# Volymprov – köpa efter en dag med ovanligt hög omsättning ({idag})\n")
    if demo:
        rader.append("> **DEMO** – påhittade kurser där spikarna saknar effekt. Siffrorna ska ligga runt noll.\n")
    rader.append(f"Period {df['datum'].min():%Y-%m-%d} – {df['datum'].max():%Y-%m-%d}, {df['ticker'].nunique()} "
                 f"aktier med minst 5 MSEK omsättning per dag. Allt mäts **mot marknaden** (lika viktat snitt) "
                 "från köpet dagen efter spiken. Snitt kapade vid 1/99 % så enstaka raketer inte styr.\n")
    rader.append("**Spik** = dagens omsättning minst 3 × medianen de 60 dagarna innan, och ingen spik i samma "
                 "aktie de 20 dagarna innan.\n")

    # --- Kraven ---------------------------------------------------------------
    t, nman = manads_t(upp)
    m20 = snitt(upp["h20"])
    per_ar = {a: snitt(g["h20"]) for a, g in upp.groupby("ar") if len(g) >= 20}
    pos_ar = sum(1 for v in per_ar.values() if v > 0)
    h1 = snitt(upp.loc[upp["ar"] < mitt, "h20"])
    h2 = snitt(upp.loc[upp["ar"] >= mitt, "h20"])
    grann = {tr: snitt(alla[tr].loc[alla[tr]["dag"] > 0, "h20"]) for tr in GRANNAR}
    utan = upp[(~upp["vid_rapport"]) & upp["ar"].isin(tackta)]
    m_utan = snitt(utan["h20"]) if len(utan) >= 50 else np.nan
    krav = [
        ("1. +20 d över 0 med t ≥ 2 (månadssnitt)", f"{p(m20)}, t = {t:.1f} ({nman} månader)",
         bool(m20 > 0 and t >= 2)),
        ("2. +20 d efter kostnad över 0", p(m20 - KOSTNAD), bool(m20 - KOSTNAD > 0)),
        ("3. Positivt minst 70 % av åren", f"{pos_ar} av {len(per_ar)} år",
         bool(per_ar and pos_ar / len(per_ar) >= MIN_ANDEL_AR)),
        ("4. Positivt i båda halvorna", f"före {mitt}: {p(h1)}, från {mitt}: {p(h2)}", bool(h1 > 0 and h2 > 0)),
        ("5. Grannarna 2 × och 5 × positiva efter kostnad",
         ", ".join(f"{tr:g} ×: {p(v - KOSTNAD)}" for tr, v in grann.items()),
         bool(all(v - KOSTNAD > 0 for v in grann.values()))),
        ("6. Utan rapportdagar positivt efter kostnad",
         (f"{p(m_utan - KOSTNAD)} ({len(utan)} spikar, år {min(tackta)}–{max(tackta)})" if tackta and len(utan) >= 50
          else "för lite rapportdata"), bool(np.isfinite(m_utan) and m_utan - KOSTNAD > 0)),
    ]
    klarade = sum(k[2] for k in krav)
    rader.append("## Kraven (bestämda innan körningen)\n")
    rader.append("Huvudhypotesen: **uppgång på hög omsättning** – spik ≥ 3 × och kursen steg under spikdagen.\n")
    rader.append(tabell(["Krav", "Utfall", ""], [[a, b, "✅" if c else "❌"] for a, b, c in krav]))
    slutsats = ("**Alla sex krav klarade** – värt att bygga som strategi med framåttest." if klarade == 6 else
                f"**{klarade} av 6 krav klarade** – inte tillräckligt för en egen strategi.")
    rader.append(f"\n{slutsats}\n")

    # --- Efter dagens rörelse -------------------------------------------------
    rader.append("## Vem hade bråttom? Uppdelat efter kursrörelsen på spikdagen\n")
    rader.append("Varje affär har en köpare och en säljare. Steg kursen på hög omsättning var köparna ivrigast.\n")
    ordning = ["Upp mer än 5 %", "Upp 0–5 %", "Ned 0–5 %", "Ned mer än 5 %"]
    g = df.assign(rorelse=df["dag"].map(rorelse))
    rader.append(tabell(RUBRIK, [rad_for("Alla spikar", df), rad_for("**Upp (huvudhypotesen)**", upp),
                                 rad_for("Ned", ned)]
                        + [rad_for(o, g[g["rorelse"] == o]) for o in ordning]))
    rader.append("\n*Väntedagen* = vad kursen gjorde mot marknaden mellan spikdagens stängning och köpet dagen efter "
                 "(det man missar genom att inte hinna köpa samma dag).\n")

    # --- Hur stor spik --------------------------------------------------------
    rader.append("## Hur stor spik? (bara uppgångar)\n")
    rr = []
    for tr in sorted(alla):
        u = alla[tr][alla[tr]["dag"] > 0]
        rr.append(rad_for(f"≥ {tr:g} × normal", u))
    rader.append(tabell(RUBRIK, rr))
    if len(upp) >= 100:
        q = pd.qcut(upp["kvot"].rank(method="first"), 5, labels=False)
        rq = []
        for i in range(5):
            gg = upp[q == i]
            rq.append(rad_for(f"{i + 1}: {gg['kvot'].min():.1f}–{gg['kvot'].max():.1f} ×", gg))
        rader.append("\nFemtedelar av spikens storlek (inom ≥ 3 ×):\n")
        rader.append(tabell(RUBRIK, rq))

    # --- Rapport eller inte ---------------------------------------------------
    rader.append("\n## Rapportdag eller vanlig dag? (bara uppgångar)\n")
    if tackta:
        u = upp[upp["ar"].isin(tackta)]
        rader.append(f"Bara år där rapportdatumen täcker minst 70 % av bolagen: {', '.join(map(str, sorted(tackta)))}.\n")
        rader.append(tabell(RUBRIK, [rad_for("Vid rapport (±3 dagar)", u[u["vid_rapport"]]),
                                     rad_for("Utan rapport", u[~u["vid_rapport"]])]))
    else:
        rader.append("För lite rapportdata för att dela upp.\n")

    # --- Storlek på bolaget ---------------------------------------------------
    if len(upp) >= 60:
        rader.append("\n## Hur likvid aktie? (bara uppgångar, omsättning per dag innan spiken)\n")
        q = pd.qcut(upp["likv"].rank(method="first"), 3, labels=False)
        namn = ["Lägst tredjedel", "Mitten", "Högst tredjedel"]
        rl = []
        for i in range(3):
            gg = upp[q == i]
            rl.append(rad_for(f"{namn[i]} ({gg['likv'].min() / 1e6:.0f}–{gg['likv'].max() / 1e6:.0f} MSEK)", gg))
        rader.append(tabell(RUBRIK, rl))

    # --- År för år ------------------------------------------------------------
    rader.append("\n## År för år (+20 d mot marknaden)\n")
    ra_rader = []
    for a in ar:
        u, nn = upp[upp["ar"] == a], ned[ned["ar"] == a]
        x = kapa(u["h20"]).dropna()
        ra_rader.append([str(a), str(len(u)), p(x.mean()) if len(x) >= 10 else "–",
                         p(x.median()) if len(x) >= 10 else "–",
                         p(x.mean() - KOSTNAD) if len(x) >= 10 else "–",
                         p(snitt(nn["h20"])) if len(nn) >= 10 else "–"])
    rader.append(tabell(["År", "Spikar upp", "Upp: snitt", "Upp: median", "Upp: efter kostnad", "Ned: snitt"],
                        ra_rader))

    rader.append("\n## Att tänka på\n")
    rader.append("- Händelser samma vecka rör sig tillsammans. Därför räknas t-värdet på månadssnitt.\n"
                 "- Bara bolag som är noterade idag ingår (överlevnadsfel, mätt tidigare som litet).\n"
                 "- Kraven bestämdes innan körningen och ändras inte i efterhand.\n")

    md = "\n".join(rader)
    m = utmapp / "analys"
    m.mkdir(parents=True, exist_ok=True)
    fil = m / f"volymprov_{idag}.md"
    fil.write_text(md, encoding="utf-8")
    (m / f"volymprov_{idag}.html").write_text(ra._html(md, "Volymprov"), encoding="utf-8")
    df.to_csv(m / "volymhandelser.csv", index=False)
    return fil, md


def main() -> int:
    a = argparse.ArgumentParser(description="Händelsestudie: köpa efter ovanligt hög omsättning")
    a.add_argument("--utmapp", default=sc.KONFIG["utmapp"])
    a.add_argument("--tickers", default=str(MAPP / "tickers_se.csv"))
    a.add_argument("--ar", type=int, default=10, help="år med kurser (10 = samma som insideranalys --ar 10)")
    a.add_argument("--ny", action="store_true", help="hämta om kurserna även om de sparade är nya")
    a.add_argument("--demo", action="store_true")
    arg = a.parse_args()
    utmapp = Path(arg.utmapp).expanduser()
    tickers = list(sc.las_tickers(Path(arg.tickers))["ticker"])
    if arg.demo:
        kurser, volym = demo_data(tickers)
    else:
        kurser, volym = ia.las_kurser(utmapp, tickers, arg.ar, False, arg.ny)
    b = bygg(kurser, volym, ia.ticker_per_bolag(kurser, volym))
    alla = {tr: handelser(b, tr) for tr in sorted({TROSKEL, *GRANNAR})}
    if alla[TROSKEL].empty:
        print("Inga spikar hittades.", file=sys.stderr)
        return 1
    rapporter = ia.rapportdagar(utmapp, arg.demo, kurser)
    tackta = set()
    for tr in alla:
        alla[tr], t = markera_rapport(alla[tr], rapporter)
        if tr == TROSKEL:
            tackta = t
    fil, md = skriv(alla, tackta, utmapp, arg.demo)
    print(md)
    print(f"Sparat: {fil} (+ .html och analys/volymhandelser.csv)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
