# How cityheat works

This guide explains the whole project in simple English: the idea, the data, each step of the calculation, the code, and the questions a reviewer may ask. It explains the rules but does not set them. If this guide and [DECISIONS.md](../DECISIONS.md) disagree, DECISIONS.md is right.

There are no study results yet. The only real measurements below come from the pilot: 11 days around Lahore in May 2020, which are left out of the study.

## 1. The idea in one minute

Many studies measure how much warmer a city is than the countryside around it. If the city is 1 degree warmer, they call it a heat island.

But take a piece of farmland with no city on it, and compare it with the land around it. The difference is not zero either. One field is wet and another is dry. One place is higher than another.

So the project asks: **is the city's difference bigger than the differences that ordinary countryside shows?**

It is like asking whether someone is tall. Knowing that they are 180 cm is not enough. You also need to know how tall people normally are.

## 2. Words you need

| Word | Meaning |
|---|---|
| Surface temperature | How hot the ground, roofs, roads and leaves are. It is not the temperature of the air |
| Kelvin (K) | A temperature unit. A difference of 1 K is the same as a difference of 1 °C |
| MODIS | The instrument that measures the temperature. It flies on two satellites, Terra and Aqua |
| Cell | One square of the map, 1 km by 1 km |
| Tile | One large square of the MODIS world map, about 1100 km wide. All our cities are in tile h24v05 |
| Countryside | The land 10 to 30 km from the city that is not built-up, not water, and at a similar height |
| Background place | A rural place where we put the shape of the city, to see what countryside does without a city |
| Background range | The differences that ordinary countryside shows. A city inside it does not stand out |
| Median | The middle value when you sort the numbers |
| Standard deviation (spread) | How far the values usually lie from their average |

## 3. The data

| What | Source | Used for |
|---|---|---|
| Surface temperature | MODIS, Terra and Aqua, one day and one night value per day | The measurement |
| Land cover | ESA WorldCover 2021, 10 m detail | Finding city, water, cropland and countryside |
| Height | Copernicus DEM, 90 m | Leaving out hills and valleys |

The study uses May and June of 2016 to 2022. That is 832 temperature files, about 2.4 GB. All of it is free. The satellite cannot see through clouds, so the study describes clear days only.

## 4. How one city is measured

```
maps ──> find the city ──> find its countryside ──> find background places
                                                         │
temperature files ──> drop bad pixels ──> one value per day ──> per year ──> one result
                                                         │
                         result compared with the background range ──> verdict
```

**Step 1. Find the city.** A cell belongs to the city if at least half of it is built-up. Cells that touch form a group. The largest group near the centre point is the city. No official border is used, because a border often includes a lot of farmland.

**Step 2. Find its countryside.** We take the cells 10 to 30 km from the city that are less than 10% built-up, less than 10% water, and within 100 m of the city's height. Height matters because higher land is usually cooler.

**Step 3. Find the background places.** We move the shape of the city over the map in steps of 5 km, up to 100 km away. We keep a place if at least 90% of it is rural and its land is like the city's: the height within 100 m, and the share of cropland around it within 20 points. Each place gets its own countryside, found by the same rules.

**Step 4. Drop bad pixels.** Each MODIS pixel comes with a quality flag. We keep pixels whose average error is 2 K or less.

**Step 5. One value for each day.** Mean of the city cells minus mean of the countryside cells. The day counts only if at least 80% of the cells on both sides have a good pixel.

**Step 6. One value for each year, then one result.** The year value is the median of its days, and a year needs at least 10 good days. The result is the mean of the year values, and at least 6 of the 7 years are needed.

Every background place goes through steps 4 to 6 in the same way. Terra and Aqua are never mixed, and neither are day and night. So each city gets four results.

**Step 7. Compare.** The spread of the background places gives the background range. The city gets a verdict:

| Verdict | Meaning |
|---|---|
| WARMER | Above the range. The city stands out |
| COOLER | Below the range. The city stands out |
| NOT DISTINGUISHABLE | Inside the range. We cannot tell the city from ordinary countryside |
| INSUFFICIENT DATA | Too few good days, years or background places |

NOT DISTINGUISHABLE does not mean "no heat island". It means "we cannot tell".

## 5. The background range, with real numbers

These are the pilot numbers for Lahore on Terra at night, from [pilot.txt](pilot.txt).

- There were 258 background places. Of these, 16 do not overlap each other.
- Their average difference was about -0.22 K, with a spread of 0.28 K.
- The formula is: average ± t × spread × √(1 + 1/16). For 16 separate places, t is 2.13.
- 2.13 × 0.28 × 1.03 is about 0.61. So the range goes from **-0.84 to +0.39 K**.
- Lahore was **+5.27 K**. That is far above the range, so the verdict was WARMER.

By day, the same places spread much more, 1.53 K. The range went from -3.53 to +3.22 K. Lahore was -0.29 K, well inside it, so the verdict was NOT DISTINGUISHABLE.

**Why 16 and not 258?** Overlapping places share the same ground, so they are not 258 independent facts. Using the smaller number makes the range wider and more careful.

**The size.** The report also says how big the city's own effect can be. Take the city's value and subtract the two ends of the range. For Lahore by day: -0.29 - 3.22 = -3.51, and -0.29 + 3.53 = +3.24. So the effect of the city lies between about -3.5 and +3.2 K. That tells you more than "cannot tell" alone.

## 6. The check and the three claims

They were written and published before any study temperature was opened.

| | Claim in simple words | Why it is there |
|---|---|---|
| Check | At night, at least 80% of the cities are simply warmer than their countryside, on both satellites | Other studies already found this. If it fails, something may be wrong with the tool, so H2 and H3 are not interpreted |
| H1 | At night, at least 80% of the cities stand out as warmer, on both satellites | Harder than the check. A city must be warmer by more than uneven countryside shows |
| H2 | By day, at least 75% of the cities that look clearly different in a simple test do not stand out from countryside | The main claim. It tests a common way of thinking about heat islands |
| H3 | At night, the quality filter changes the result by at least 1 K in at least half of the cities, on both satellites | It shows how much one choice about bad pixels matters |

**"The simple test"** asks only whether the yearly values of a city are clearly different from zero. It does not ask what countryside does. The report also counts how often this test calls a place *without any city* clearly different.

The study has 15 cities. Lahore does not count because its pilot data was seen. Srinagar and Dehradun cannot count because no rural place near them has similar land. So at most 12 cities count.

## 7. Why the plan came before the data

If you look at the data first, it is easy to choose rules that give a nice result, even without noticing. So the order was:

1. Write the rules and publish them.
2. Publish the list of cities, made from maps only.
3. Publish the predictions.
4. Send the plan to reviewers.
5. Only then open the data, and run the study once.

Any change to a rule must be written in section 7 of DECISIONS.md, with a date and a reason, before anything is run.

## 8. How we know the code works

- **Fake cities.** We build a fake city that is exactly 2 K warmer. The tool must answer 2 K. With 0 K built in, it must not call the city warmer.
- **Automatic tests.** 234 tests check the rules one by one.
- **It stops when something is wrong.** For example, if one of the 832 files is missing, or if a day from the pilot appears. It also refuses to show a study city early, before the study has run. It never fills a gap with a guess.
- **False alarms.** We also treated ordinary farmland as if it were a city. Only about 5% of such places should stand out. For most city shapes that was true. For the largest shape, Lahore's, it was 23% for Terra at night, so the test is less reliable for very large cities. On made-up landscapes with the real maps, a city without any effect stood out in 1 to 10% of cases ([random_landscapes.txt](random_landscapes.txt)).

## 9. What is in the project

| File | What it does |
|---|---|
| `DECISIONS.md` | The rules, the claims, the predictions and every change |
| `src/cityheat/settings.py` | All the fixed numbers, in one place |
| `src/cityheat/cities.toml` | The 15 cities |
| `src/cityheat/data.py` | Downloads the maps and the temperature files, and checks them |
| `src/cityheat/grid.py` | The 1 km map, and which satellite pixel belongs to each cell |
| `src/cityheat/masks.py` | Finds the city, the countryside and the background places (steps 1 to 3) |
| `src/cityheat/stats.py` | Pixels to days, years and results, and the background range (steps 4 to 7) |
| `src/cityheat/analysis.py` | Puts the steps together for every city |
| `src/cityheat/verdict.py` | Gives the verdicts, the check and the counts for H1, H2 and H3 |
| `src/cityheat/report.py` | Prints the answer as text |
| `src/cityheat/cli.py` | The command `cityheat run` |
| `tests/` | The automatic tests |

These scripts made the files in `docs/`:

| Script | Output | Question it answers |
|---|---|---|
| `scripts/list_cities.py` | `city_list.txt` | Which cities follow the rule? |
| `scripts/pilot.py` | `pilot.txt` | What did the 11 days around Lahore show? |
| `scripts/seen_land.py` | `seen_land.txt` | Which other cities' land was seen in the pilot? |
| `scripts/similar_land.py` | `similar_land.txt` | Which background places have land like the city's? |
| `scripts/random_landscapes.py` | `random_landscapes.txt` | How often does a city without any effect stand out? (made-up temperatures) |
| `scripts/claims_sensitivity.py` | `claims_sensitivity.txt` | How likely is each claim to hold? (made-up temperatures) |
| `scripts/detection_limit.py` | `detection_limit.txt` | How big must a difference be to stand out? (made-up temperatures) |

## 10. Questions a reviewer may ask

**Why not use the city's official border?** Borders often include farmland.

**Why at least 50% built-up?** So that a "city" cell is mostly city. The report also shows the result for 25% and 80%.

**Why 10 to 30 km?** Closer land is mixed with suburbs. Land much further away has different weather. The report also shows 5 to 20 km.

**Why only up to 2022?** After that, both satellites drift and pass at different times of the day.

**Is the city just another random place?** No, and this is a real weakness. Cities often stand by rivers or on good soil. The test cannot fully correct for that.

**Does "cannot tell" by day only mean that your test is weak?** Partly. By day, a city must differ by about 3 to 4 K to stand out. That is why the size is always reported beside the verdict.

**Do the results tell us why a city is warm?** No. They show a difference, not its cause.

**Did AI do this?** An AI tool wrote the code and helped to design the test. The owner chose the project, approved the rules and made the predictions.
