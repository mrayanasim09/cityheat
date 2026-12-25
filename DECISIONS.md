# Decisions

These rules were written on 25 December 2026 and committed before any code in this repository, and before any temperature from the test period was opened.

**What had already been seen.** An older, private project looked at MODIS data for Lahore for 15 to 25 May 2020 (11 days). Several rules below were chosen because of what those days showed. Those are marked *(seen)*. The 11 days are left out of every result.

**How to change a rule.** Do not edit sections 1 to 6 after milestone M2. Add a dated entry in section 7 with the reason, commit it, and only then run anything.

---

## 1. Data

- **Temperature:** MODIS daily land surface temperature, collection 6.1. Terra (MOD11A1) and Aqua (MYD11A1), day and night, from Microsoft Planetary Computer.
- **Period:** 1 May to 30 June, 2016 to 2026. The city map is from 2021, so older years would mix city growth with heat.
- **Left out for Lahore:** 15 to 25 May 2020. If one of these days reaches the analysis, the tool stops.
- **City map:** ESA WorldCover 2021 (v200), read at about 40 m to keep the download small. In a 20 km block around Lahore this gives a built-up share 1.6 percentage points higher than the full 10 m map (72.8% against 71.1%). The three city definitions differ by far more than that.
- **Height:** Copernicus DEM, 90 m.
- **Grid:** 220 x 220 cells of 1 km, in the UTM zone of the centre point. Maps are averaged onto it. MODIS uses the nearest pixel.
- **Lahore centre point:** 31.55 N, 74.34 E.
- **Same day delivered twice:** use the file with the newest production time.
- **Download limit:** 2 GB. Beyond that the tool stops and asks.

## 2. City and countryside

"Built-up", "water" and "cropland" are the share of a 1 km cell with that class. A cell without map data never counts.

**City**
- Primary: cells at least 50% built-up *(seen)*. Alternatives: at least 25%, at least 80%.
- Cells that touch, also at corners, form a group. Use the largest group with a cell within 15 km of the centre point. If two are equal, use the nearer one.

**Countryside**
- Primary: 10 to 30 km from the nearest city cell, under 10% built-up, under 10% water, and within 100 m of the city's median height.
- Alternative 1: same distance, water and height rules, at least 70% cropland instead of the built-up rule.
- Alternative 2: as primary, but 5 to 20 km.
- Directions *(seen)*: the primary countryside split into North, East, South and West quarters, by bearing from the middle of the city.

**Limits**
- At least 30 city cells and 300 countryside cells. Otherwise that definition is missing.
- City and countryside must lie in one MODIS tile. Otherwise the tool stops.

No administrative boundary and no national border is used. Lahore's countryside therefore includes land in India.

## 3. Which pixels, days and years count

- **Pixel** *(seen)*: temperature present, and flagged with an error of 2 K or better (QC bits 0-1 are 00 or 01, and bits 6-7 are 00 or 01). The stricter common filter (bits 0-1 are 00) is reported in one line only: the median share of city cells it keeps. In the 11 days seen it removed most of the city and almost none of the countryside.
- **Impossible values:** pixels outside 200 to 360 K are dropped and counted. If they are more than 1% of a day's pixels, the tool stops.
- **Day** *(seen)*: at least 80% of the city cells **and** 80% of the countryside cells have a valid pixel.
- **Year:** at least 10 days.
- **Result:** at least 8 years.

Coverage is tested for each definition separately.

## 4. The number

- Day value = mean of city cells minus mean of countryside cells.
- Year value = median of its day values.
- Result = mean of the year values, with a 95% t-interval across years.
- 13 results for each satellite, for day and for night: 3 city x 3 countryside definitions, plus the primary city against each of the 4 directions.
- Terra and Aqua are never combined. Day and night are never combined.
- The interval covers differences between years only. The spread between definitions is shown beside it and never merged into it.
- If all year values of a result are identical, the tool stops: that is a data fault.

## 5. Background check and verdict

**Background check.** Move the primary city's shape, without turning it, in steps of 5 km up to 100 km. A place is used if at least 90% of its cells are rural (under 10% built-up, under 10% water, within 100 m of the city's median height). Its value is found by the same rules, against the city's own primary countryside. Report the lowest and highest value, the number of places, and how many do not overlap (picked in order, first come first kept). No p-value is given, because the places overlap.

Using the city's own countryside means that real regional differences widen the range. That makes it harder to call a city warmer, which is the safe direction.

**Verdict.** One for each satellite, for day and for night. First match wins. "Clearly" means the whole 95% interval is on that side of zero. The shares of results above and below zero are always printed.

| Verdict | When |
|---|---|
| INSUFFICIENT DATA | The primary result is missing, or fewer than 7 of the 13 count |
| DEPENDS ON DEFINITION | At least 20% of the results that count are clearly above zero and at least 20% clearly below |
| NO CLEAR DIFFERENCE | The primary interval includes zero |
| WITHIN BACKGROUND | The primary value is inside the background range |
| WARMER / COOLER | Every result that counts is clearly on the same side, and at least 10 separate background places exist |
| MOSTLY WARMER / COOLER | Anything else |

**Known limit.** A bias shared by all definitions is not detected, except by the background check. In a simulation with a hidden bias of 1 K, the verdict was WARMER in 99.5% of cases. Every report must say this.

## 6. Three claims about Lahore, written before looking

| | Claim | It fails if |
|---|---|---|
| C1 *(seen)* | By day, the sign differs between directions | It happens in fewer than 8 of the 11 years, on either satellite |
| C2 | By night, Lahore is WARMER on both satellites | Either satellite gives another verdict |
| C3 | The May-June 2027 value is inside an 80% range published by 25 April 2027 (Aqua, day and night) | It is outside. VOID if fewer than 10 days count |

- C1 for one year: at least one direction has a year value above zero and at least one below zero. If fewer than 8 years have values for at least two directions, C1 is NOT TESTED.
- C2 mostly checks that the tool works. Published studies already report warm nights in Lahore. It is not a discovery.
- C3 range: mean ± t(0.90, n-1) x s x sqrt(1 + 1/n), from the year values 2016 to 2026. It is only two values, so one hit or miss proves little.

## 7. Changes

None.
