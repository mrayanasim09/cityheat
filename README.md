# cityheat

**Does a city's heat-island number survive when you change the method?**

You give `cityheat` a city. It measures how much hotter the city's surface is than the countryside, by day and by night, with 13 reasonable definitions of "city" and "countryside". Then it says whether the answer holds, depends on the definition, or cannot be given because the data is too weak.

**Status: early development. There are no results yet.** The rules and the claims to be tested were written first, in [DECISIONS.md](DECISIONS.md). Lahore is the first test.

## Try it

Python 3.12 or newer.

```bash
git clone https://github.com/mrayanasim09/cityheat
cd cityheat
python3 -m venv .venv
.venv/bin/pip install -e . pytest
.venv/bin/python -m pytest
```

This shows which areas are compared for Lahore, without opening any temperature. It takes a few minutes the first time:

```bash
.venv/bin/cityheat run lahore --masks-only
```

The full command, `cityheat run lahore`, downloads about 2.4 GB. It stops and asks before passing 2 GB.

## What it cannot tell you

- It measures *surface* temperature from space, not air temperature.
- It sees clear-sky days only.
- An error shared by all 13 definitions stays hidden, unless rural places show it too.

## Where this comes from

It replaces an older, private project: a Landsat study of Lahore, entered in the Ecoview 2026 competition. A later check found several errors in that study, and some of its claims were withdrawn. The biggest lesson was that its "city" was a whole district that is mostly farmland. Looking at 11 days of MODIS data from May 2020 then showed how much the number moves with the definition. Those days shaped the rules here, so they are left out of every result.

## Data

MODIS land surface temperature (NASA), ESA WorldCover 2021 (CC BY 4.0, © ESA WorldCover project / contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium) and Copernicus DEM GLO-90 (© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA), all through Microsoft Planetary Computer.

## Licence and AI use

MIT licence. AI tools helped to write the code; see [AI_USAGE.md](AI_USAGE.md).
