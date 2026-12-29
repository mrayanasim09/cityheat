# cityheat

**Is a city's heat island bigger than what ordinary countryside shows?**

Satellites can show that a city's surface is warmer than the land around it. But one patch of farmland is often warmer than the land around it too, with no city there. `cityheat` measures both. It moves the shape of the city to many rural places nearby, repeats the same measurement there, and calls the city warmer only if it stands out from them.

**Status: early development. There are no results yet.** The rules, the list of cities and the claims to be tested were written first, in [DECISIONS.md](DECISIONS.md). [How cityheat works](docs/HOW_IT_WORKS.md) explains the whole project in simple English.

## Try it

Python 3.12 or newer.

```bash
git clone https://github.com/mrayanasim09/cityheat
cd cityheat
python3 -m venv .venv
.venv/bin/pip install -e . pytest
.venv/bin/python -m pytest
```

This shows which areas are compared for one city, without opening any temperature. It takes a few minutes the first time:

```bash
.venv/bin/cityheat run lahore --masks-only
```

The full study measures 15 cities. It needs about 2.4 GB of temperatures and up to 1 GB of maps. The tool stops before passing 2 GB, so the limit must be raised:

```bash
.venv/bin/cityheat run --max-gb 5
```

The study is on hold until its plan has been reviewed. Until it has run, its cities cannot be measured one by one. It also needs a git clone without changed files, so that the result can name the code that made it.

To repeat the study with the same library versions (Python 3.12), install with these two lines:

```bash
.venv/bin/pip install -r requirements-lock.txt
.venv/bin/pip install -e . --no-deps
```

A run never replaces an earlier result: move the old file or choose another folder with `--out`. The result file lists the images, the code version and the library versions it was made from.

For another city, write a small file and run `cityheat run mycity.toml --max-gb 5`:

```toml
[[city]]
name = "My City"
lon = 73.05
lat = 33.60
```

If you want to push changes, first turn on the check that keeps private and very large files out:

```bash
git config core.hooksPath .githooks
```

## How this fits with earlier work

It is already known that the number depends on the method:
- [Liu et al. 2024](https://www.osti.gov/biblio/2483648) compared a dozen methods in 104 arid cities. By day, the sign flipped in nearly half of them.
- [Yang et al. 2023](https://www.pnnl.gov/publications/influence-urban-extent-discrepancy-estimation-surface-urban-heat-island-intensity) showed the effect of the city's outline in 892 cities.
- [Lai et al. 2017](https://isprs-archives.copernicus.org/articles/XLII-2-W7/515/2017/) showed the effect of the quality filter in 86 Chinese cities.
- [Kumar et al. 2017](https://pmc.ncbi.nlm.nih.gov/articles/PMC5656645) found that over 60% of India's urban areas are cooler than their surroundings by day, and about 90% are warmer at night.

What `cityheat` adds is the comparison with moved city shapes. We found no earlier study that uses it as the test for a heat island, but our search was short. If you know one, please open an issue.

## What it cannot tell you

- It measures *surface* temperature from space, not air temperature.
- It sees clear-sky days only.
- NOT DISTINGUISHABLE means "cannot tell", not "no heat island". By day, a city may need to differ by 3 K or more to stand out.
- Cities are not placed at random. If they stand on special land, the comparison cannot fully correct for that.

## Where this comes from

It replaces an older, private project: a Landsat study of Lahore, entered in the Ecoview 2026 competition. A later check found several errors in that study, and some of its claims were withdrawn. Looking at 11 days of MODIS data from May 2020 then shaped the rules here, so those days are left out of every result, and Lahore is left out of the claims.

## Data

MODIS land surface temperature (NASA), ESA WorldCover 2021 (CC BY 4.0, © ESA WorldCover project / contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium) and Copernicus DEM GLO-90 (© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA), all through Microsoft Planetary Computer.

## Questions, licence and AI use

To report a problem or suggest a change, see [CONTRIBUTING.md](CONTRIBUTING.md). MIT licence. AI tools helped to write the code.
