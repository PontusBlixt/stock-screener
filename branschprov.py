#!/usr/bin/env python3
"""
Branschprov – säger branschkollegornas rapporter något om bolagets egen rapport?
================================================================================

Idén (Pontus, 2026-12-03): andra bolags kurser kan avslöja något om en rapport innan den kommer.
Forskningen kallar det "information transfer": när bolag i samma bransch rapporterar tidigt i
rapportsäsongen får man en ledtråd om hur det går för resten av branschen, och marknaden är ofta
långsam att räkna in den för bolagen som rapporterar senare (t.ex. Thomas & Zhang 2008).

Händelse = varje rapport i ett bolag med minst 5 MSEK omsättning per dag.
  Beslutsdag  = 10 handelsdagar före bolagets rapport (rapportdatumet är känt i förväg – bolagen
                publicerar sin finansiella kalender).
  Signal      = SNITTET av kursreaktionen (dag −1 → +1 mot marknaden) för branschkollegor som rapporterat
                de senaste 45 dagarna och vars reaktion var klar senast beslutsdagen. Minst 2 kollegor.
                Varje kollegas reaktion kapas vid ±30 %.
  Bransch     = Yahoos bransch ("industry") om minst 5 bolag i listan har den, annars Yahoos sektor.
  Köp         = stängningen på beslutsdagen.  Sälj = stängningen dagen efter rapporten.
  Mått        = avkastning mot marknaden (lika viktat snitt):
                  inför    (−10 → −1)
                  reaktion (−1 → +1)
                  totalt   (−10 → +1)   <- huvudmåttet, det man faktiskt hade tjänat
                och andelen som slog analytikernas vinstförväntan.

KRAV (bestämda 2026-12-03, INNAN första körningen på riktig data – ändras inte efteråt)
Rapporterna delas i fem lika stora grupper efter signalen. Huvudhypotesen gäller den översta femtedelen
(kollegorna fick starkast reaktion). För att vara värt en strategi med framåttest ska ALLA sex hålla:
  1. Översta femtedelen: totalt över 0 med t-värde minst 2 räknat på månadssnitt.
  2. Översta minus nedersta femtedelen över 0 med t-värde minst 2.
  3. Ordnad effekt: femtedel 5 > femtedel 3 > femtedel 1.
  4. Översta femtedelen (femtedelar räknade inom varje år) positiv minst 70 % av åren.
  5. Översta femtedelen efter kostnad (0,7 % tur och retur) över 0.
  6. Grannregel: grupperat på bara sektor ger också översta femtedelen över nedersta.

Data
  analys/kurser_10y.csv, volym_10y.csv   samma 10 års kurser som insideranalys --ar 10
  rapporter/historik.csv                 rapportdatum och EPS-överraskning
  nyckeltal/<senaste>.csv                sektor och bransch (dagens indelning – bolag byter sällan bransch)

Resultat
  <utmapp>/analys/branschprov_ÅÅÅÅ-MM-DD.md och .html
  <utmapp>/analys/branschhandelser.csv    varje rapport med signal och mått

Begränsningar
  - Överlevnadsfel: bara bolag som är noterade idag.
  - Branschindelningen är dagens och grov (Yahoo). Små branscher slås ihop till sektor.
  - Rapporter samma vecka i samma bransch rör sig tillsammans – därför t-värde på månadssnitt.
  - Inget här påverkar rapporten, strategierna eller reglerna.

Körning:
  ./venv/bin/python branschprov.py --utmapp /srv/storage/aktiedata
  ./venv/bin/python branschprov.py --demo        (påhittad data utan effekt – bara för att testa koden)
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
KOSTNAD = ra.KOSTNAD_TUR_RETUR
FORE = 10                 # beslutsdag = 10 handelsdagar före rapporten
KOLLEGA_DAGAR = 45        # kollegornas rapporter de senaste 45 kalenderdagarna
MIN_KOLLEGOR = 2
KAPA_REAKTION = 0.30
MIN_BRANSCH = 5           # bolag i listan för att en bransch ska användas, annars sektor
MIN_OMS = 5e6
MIN_ANDEL_AR = 0.7


# ---------------------------------------------------------------------------
# DATA
# ---------------------------------------------------------------------------
def las_branscher(utmapp: Path, tickers: list[str], demo: bool) -> pd.DataFrame:
    if demo:
        rng = np.random.default_rng(3)
        sek = ["Industrials", "Technology", "Financial Services", "Healthcare", "Real Estate", "Consumer Cyclical"]
        return pd.DataFrame({"ticker": tickers, "sektor": rng.choice(sek, len(tickers)),
                             "bransch": rng.choice([f"B{i}" for i in range(15)], len(tickers))})
    m = utmapp / "nyckeltal"
    filer = sorted(m.glob("????-??-??.csv")) if m.exists() else []
    if not filer:
        raise SystemExit(f"Hittar inga nyckeltalsfiler i {m} – sektor och bransch behövs.")
    d = pd.read_csv(filer[-1], usecols=["ticker", "sektor", "bransch"])
    return d.dropna(subset=["sektor"])


def grupper(br: pd.DataFrame) -> tuple[dict[str, str], dict[str, str]]:
    """ticker -> grupp (bransch, eller sektor om branschen är liten) och ticker -> sektor."""
    br = br.copy()
    br["bolag"] = br["ticker"].map(sc.bolagsnyckel)
    storlek = br.drop_duplicates("bolag").groupby("bransch")["bolag"].count()
    stora = set(storlek[storlek >= MIN_BRANSCH].index)
    br["grupp"] = np.where(br["bransch"].isin(stora), br["bransch"], "Sektor: " + br["sektor"].astype(str))
    return dict(zip(br["ticker"], br["grupp"])), dict(zip(br["ticker"], br["sektor"]))


# ---------------------------------------------------------------------------
# HÄNDELSER
# ---------------------------------------------------------------------------
def bygg(rapporter: pd.DataFrame, kurser: pd.DataFrame, volym: pd.DataFrame,
         bolag_ticker: dict, grupp: dict, sektor: dict) -> pd.DataFrame:
    tick = set(bolag_ticker.values())
    r = rapporter[rapporter["ticker"].isin(tick) & rapporter["ticker"].isin(grupp)]
    k = kurser[~kurser.index.duplicated()].sort_index()
    ev = ra.handelser(r, k, volym)          # reaktion (−1 → +1 mot marknaden) per rapport
    if ev.empty:
        return ev
    dagar = k.index
    m = ra.marknad(k).reindex(dagar).ffill().to_numpy()
    ev["pos"] = dagar.searchsorted(pd.DatetimeIndex(ev["dag0"]))
    ev["grupp"] = ev["ticker"].map(grupp)
    ev["sektor"] = ev["ticker"].map(sektor)
    ev["bolag"] = ev["ticker"].map(sc.bolagsnyckel)
    ev["reaktion_k"] = ev["reaktion"].clip(-KAPA_REAKTION, KAPA_REAKTION)

    # Egna mått från beslutsdagen
    kol = {t: k[t].to_numpy() for t in ev["ticker"].unique()}
    oms = {t: (k[t] * volym[t].reindex(dagar)).to_numpy() for t in ev["ticker"].unique() if t in volym.columns}

    def avk(c, a, b):
        if a < 0 or b >= len(c) or not (np.isfinite(c[a]) and np.isfinite(c[b]) and c[a] > 0
                                        and np.isfinite(m[a]) and np.isfinite(m[b])):
            return np.nan
        return (c[b] / c[a] - 1) - (m[b] / m[a] - 1)

    fore, tot, likv = [], [], []
    for t, i in zip(ev["ticker"], ev["pos"]):
        c, t0 = kol[t], i - FORE
        fore.append(avk(c, t0, i - 1))
        tot.append(avk(c, t0, i + 1))
        o = oms.get(t)
        likv.append(np.nanmean(o[max(t0 - 20, 0):t0]) if o is not None and t0 > 20 else np.nan)
    ev["inför"], ev["totalt"], ev["likv"] = fore, tot, likv

    # Signal: kollegornas reaktion, klar senast beslutsdagen
    for namn, nyckel in (("signal", "grupp"), ("signal_sektor", "sektor")):
        sig, antal = np.full(len(ev), np.nan), np.zeros(len(ev), dtype=int)
        for _, g in ev.groupby(nyckel):
            pos = g["pos"].to_numpy()
            d0 = g["dag0"].to_numpy(dtype="datetime64[D]")
            bo = g["bolag"].to_numpy()
            rk = g["reaktion_k"].to_numpy()
            for rad, i, d, b in zip(g.index, pos, d0, bo):
                t0 = i - FORE
                v = ((pos + 1 <= t0) & (d0 >= d - np.timedelta64(KOLLEGA_DAGAR, "D")) & (bo != b) & np.isfinite(rk))
                if v.sum() >= MIN_KOLLEGOR:
                    # en reaktion per kollega (den senaste om en kollega rapporterat två gånger)
                    s = pd.Series(rk[v], index=bo[v]).groupby(level=0).last()
                    if len(s) >= MIN_KOLLEGOR:
                        sig[ev.index.get_loc(rad)] = s.mean()
                        antal[ev.index.get_loc(rad)] = len(s)
        ev[namn] = sig
        ev[namn + "_antal"] = antal
    ev["slog_eps"] = np.where(ev["overraskning_pct"].notna(), (ev["overraskning_pct"] > 0).astype(float), np.nan)
    ev = ev[(ev["likv"] >= MIN_OMS) & ev["totalt"].notna()]
    return ev.reset_index(drop=True)


# ---------------------------------------------------------------------------
# STATISTIK
# ---------------------------------------------------------------------------
def kapa(x) -> pd.Series:
    return ia.kapa(pd.Series(x, dtype=float))


def snitt(x) -> float:
    x = kapa(x).dropna()
    return x.mean() if len(x) else np.nan


def manads_t(g: pd.DataFrame, kol: str = "totalt") -> tuple[float, int]:
    x = g.assign(v=kapa(g[kol])).dropna(subset=["v"])
    if x.empty:
        return np.nan, 0
    s = x.groupby(x["dag0"].dt.to_period("M"))["v"].mean()
    if len(s) < 6 or s.std() == 0:
        return np.nan, len(s)
    return s.mean() / (s.std() / np.sqrt(len(s))), len(s)


def welch_t(a, b) -> float:
    a, b = kapa(a).dropna(), kapa(b).dropna()
    if len(a) < 10 or len(b) < 10:
        return np.nan
    se = np.sqrt(a.var() / len(a) + b.var() / len(b))
    return (a.mean() - b.mean()) / se if se > 0 else np.nan


def femtedel(x: pd.Series) -> pd.Series:
    return pd.qcut(x.rank(method="first"), 5, labels=False)


RUBRIK = ["", "Antal", "Signal", "Inför (−10→−1)", "Reaktion (−1→+1)", "Totalt (−10→+1)",
          "Median totalt", "Andel upp", "Efter kostnad", "Slog EPS", "t (månad)"]


def rad_for(namn: str, g: pd.DataFrame, sigkol: str = "signal") -> list[str]:
    p = ra.p
    if len(g) < 10:
        return [namn, str(len(g))] + ["–"] * (len(RUBRIK) - 2)
    x = kapa(g["totalt"]).dropna()
    t, _ = manads_t(g)
    eps = g["slog_eps"].dropna()
    return [namn, str(len(g)), p(g[sigkol].median()), p(snitt(g["inför"])), p(snitt(g["reaktion"])),
            p(x.mean()), p(x.median()), p((x > 0).mean(), 0, False), p(x.mean() - KOSTNAD),
            p(eps.mean(), 0, False) if len(eps) >= 10 else "–", f"{t:.1f}" if np.isfinite(t) else "–"]


# ---------------------------------------------------------------------------
# RAPPORT
# ---------------------------------------------------------------------------
def skriv(ev: pd.DataFrame, utmapp: Path, demo: bool) -> tuple[Path, str]:
    p, tabell = ra.p, ra.tabell
    idag = dt.date.today().isoformat()
    df = ev.dropna(subset=["signal"]).copy()
    df["q"] = femtedel(df["signal"])
    df["q_ar"] = df.groupby("ar")["signal"].transform(lambda s: femtedel(s) if len(s) >= 25 else np.nan)
    topp, botten = df[df["q"] == 4], df[df["q"] == 0]
    s = df.dropna(subset=["signal_sektor"]).copy()
    s["q"] = femtedel(s["signal_sektor"])

    t1, nman = manads_t(topp)
    m5, m3, m1 = snitt(topp["totalt"]), snitt(df.loc[df["q"] == 2, "totalt"]), snitt(botten["totalt"])
    t2 = welch_t(topp["totalt"], botten["totalt"])
    per_ar = {a: snitt(g.loc[g["q_ar"] == 4, "totalt"]) for a, g in df.groupby("ar")
              if (g["q_ar"] == 4).sum() >= 10}
    pos_ar = sum(1 for v in per_ar.values() if v > 0)
    s5, s1 = snitt(s.loc[s["q"] == 4, "totalt"]), snitt(s.loc[s["q"] == 0, "totalt"])
    krav = [
        ("1. Översta femtedelen över 0, t ≥ 2 (månadssnitt)", f"{p(m5)}, t = {t1:.1f} ({nman} månader)",
         bool(m5 > 0 and t1 >= 2)),
        ("2. Översta minus nedersta över 0, t ≥ 2", f"{p(m5 - m1)}, t = {t2:.1f}", bool(m5 - m1 > 0 and t2 >= 2)),
        ("3. Ordnad: 5 > 3 > 1", f"{p(m5)} / {p(m3)} / {p(m1)}", bool(m5 > m3 > m1)),
        ("4. Översta positiv minst 70 % av åren", f"{pos_ar} av {len(per_ar)} år",
         bool(per_ar and pos_ar / len(per_ar) >= MIN_ANDEL_AR)),
        ("5. Översta efter kostnad över 0", p(m5 - KOSTNAD), bool(m5 - KOSTNAD > 0)),
        ("6. Bara sektor: översta över nedersta", f"{p(s5)} mot {p(s1)}", bool(s5 > s1)),
    ]
    klarade = sum(k[2] for k in krav)

    rader = [f"# Branschprov – branschkollegornas rapporter som ledtråd ({idag})\n"]
    if demo:
        rader.append("> **DEMO** – påhittade kurser och rapporter utan effekt. Siffrorna ska ligga runt noll.\n")
    rader.append(f"{len(df)} rapporter {df['dag0'].min():%Y-%m-%d} – {df['dag0'].max():%Y-%m-%d} i "
                 f"{df['bolag'].nunique()} bolag med minst {MIN_KOLLEGOR} kollegor som rapporterat de senaste "
                 f"{KOLLEGA_DAGAR} dagarna ({len(ev) - len(df)} rapporter till saknade kollegor). "
                 f"Köp {FORE} handelsdagar före rapporten, sälj dagen efter. Allt mot marknaden, kapat 1/99 %.\n")
    rader.append("**Signal** = snittet av kollegornas kursreaktion på sina rapporter (dag −1 → +1 mot marknaden).\n")
    rader.append("## Kraven (bestämda innan körningen)\n")
    rader.append(tabell(["Krav", "Utfall", ""], [[a, b, "✅" if c else "❌"] for a, b, c in krav]))
    rader.append("\n" + ("**Alla sex krav klarade** – värt att bygga som strategi med framåttest." if klarade == 6
                         else f"**{klarade} av 6 krav klarade** – inte tillräckligt för en egen strategi.") + "\n")

    rader.append("## Femtedelar efter kollegornas reaktion\n")
    rader.append(tabell(RUBRIK, [rad_for(f"{i + 1}{' (svagast)' if i == 0 else ' (starkast)' if i == 4 else ''}",
                                         df[df["q"] == i]) for i in range(5)] + [rad_for("Alla", df)]))
    rader.append("\n*Slog EPS* = andelen rapporter där vinsten per aktie slog analytikernas förväntan. "
                 "Stiger den med signalen ser kollegorna verkligen något om bolagets kvartal.\n")

    rader.append("## Grannregel: bara sektor\n")
    rader.append(tabell(RUBRIK, [rad_for(f"{i + 1}", s[s["q"] == i], "signal_sektor") for i in range(5)]))

    rader.append("\n## År för år (femtedelar inom året, totalt mot marknaden)\n")
    ra_rader = []
    for a, g in df.groupby("ar"):
        t, b = g[g["q_ar"] == 4], g[g["q_ar"] == 0]
        ok = len(t) >= 10
        ra_rader.append([str(a), str(len(g)), p(snitt(t["totalt"])) if ok else "–",
                         p(snitt(t["totalt"]) - KOSTNAD) if ok else "–", p(snitt(b["totalt"])) if ok else "–",
                         p(snitt(t["totalt"]) - snitt(b["totalt"])) if ok else "–"])
    rader.append(tabell(["År", "Rapporter", "Starkast", "Starkast efter kostnad", "Svagast", "Skillnad"], ra_rader))

    rader.append("\n## Grupperna\n")
    gr = df.groupby("grupp").agg(bolag=("bolag", "nunique"), rapporter=("bolag", "size")).sort_values(
        "bolag", ascending=False)
    rader.append(tabell(["Bransch / sektor", "Bolag", "Rapporter"],
                        [[str(i), str(r.bolag), str(r.rapporter)] for i, r in gr.iterrows()]))

    rader.append("\n## Att tänka på\n")
    rader.append("- Kraven bestämdes innan körningen och ändras inte i efterhand.\n"
                 "- Branschindelningen är dagens (Yahoo) och grov.\n"
                 "- Bara bolag som är noterade idag ingår.\n")
    md = "\n".join(rader)
    m = utmapp / "analys"
    m.mkdir(parents=True, exist_ok=True)
    fil = m / f"branschprov_{idag}.md"
    fil.write_text(md, encoding="utf-8")
    (m / f"branschprov_{idag}.html").write_text(ra._html(md, "Branschprov"), encoding="utf-8")
    ev.drop(columns=["pos"]).to_csv(m / "branschhandelser.csv", index=False)
    return fil, md


def main() -> int:
    a = argparse.ArgumentParser(description="Händelsestudie: branschkollegornas rapporter som ledtråd")
    a.add_argument("--utmapp", default=sc.KONFIG["utmapp"])
    a.add_argument("--tickers", default=str(MAPP / "tickers_se.csv"))
    a.add_argument("--ar", type=int, default=10)
    a.add_argument("--ny", action="store_true")
    a.add_argument("--demo", action="store_true")
    arg = a.parse_args()
    utmapp = Path(arg.utmapp).expanduser()
    tickers = list(sc.las_tickers(Path(arg.tickers))["ticker"])
    if arg.demo:
        import volymprov
        kurser, volym = volymprov.demo_data(tickers)
        rapporter = ra.demo_rapporter(kurser)
    else:
        kurser, volym = ia.las_kurser(utmapp, tickers, arg.ar, False, arg.ny)
        rapporter = ra.las_rapporter(utmapp)
    grupp, sektor = grupper(las_branscher(utmapp, tickers, arg.demo))
    ev = bygg(rapporter, kurser, volym, ia.ticker_per_bolag(kurser, volym), grupp, sektor)
    if ev.empty or ev["signal"].notna().sum() < 100:
        print("För få rapporter med kollegor för ett test.", file=sys.stderr)
        return 1
    fil, md = skriv(ev, utmapp, arg.demo)
    print(md)
    print(f"Sparat: {fil} (+ .html och analys/branschhandelser.csv)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
