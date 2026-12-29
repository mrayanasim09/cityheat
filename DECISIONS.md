# Decisions

Written on 25 December 2026, before any temperature from the test period was opened. The first version (commit `9ed5788`) was replaced on the same day, after a second AI agent attacked it. Section 7 says what changed and why.

**What had already been seen.** An older, private project looked at MODIS data for 15 to 25 May 2020 (11 days) in a 220 km square around Lahore. Rules marked *(seen)* were chosen because of what those days showed. The 11 days are left out of every result, for every city.

**How to change a rule.** Do not edit sections 1 to 6 after milestone M2. Add a dated entry in section 7 with the reason, commit it, and only then run anything.

---

## The question

**Is a city's heat island bigger than what ordinary countryside shows?**

One patch of farmland is often warmer or cooler than the land around it, with no city there. So a difference between a city and its countryside proves little until it is compared with the differences between ordinary rural places. *(seen)*

## 1. Data

- **Temperature:** MODIS daily land surface temperature, collection 6.1. Terra (MOD11A1) and Aqua (MYD11A1), day and night, from Microsoft Planetary Computer. Whole tiles are saved once and used for every city in them.
- **Period:** 1 May to 30 June, 2016 to 2022. The city map is from 2021, so older years would mix city growth with heat. Later years are left out because both satellites drift: Terra passed before 10:15 from about October 2022, and Aqua after 13:45 from about February 2023 (NASA MODIS Land news page). A little drift before that remains.
- **Left out:** 15 to 25 May 2020. If one of these days reaches the analysis, the tool stops.
- **City map:** ESA WorldCover 2021 (v200), full 10 m detail.
- **Height:** Copernicus DEM, 90 m.
- **Grid:** 340 x 340 cells of 1 km, in the UTM zone of the centre point. Maps are averaged onto it. Each cell takes the MODIS pixel that holds its centre.
- **Same day delivered twice:** use the file with the newest production time.
- **Download limit:** 2 GB. Before passing it the tool stops; a higher limit must be given on purpose. The full study needs about 3.7 GB of temperatures and up to 1 GB of maps.

## 2. City and countryside

"Built-up", "water" and "cropland" are the share of a 1 km cell with that class. A cell without map data never counts.

- **City:** cells at least 50% built-up *(seen)*. Cells that touch, also at corners, form a group. Use the largest group with a cell within 15 km of the centre point. If two are equal, use the nearer one.
- **Countryside:** 10 to 30 km from the nearest city cell, under 10% built-up, under 10% water, and within 100 m of the city's median height.
- **Limits:** at least 30 city cells and 300 countryside cells, all in one MODIS tile. A sensitivity area (section 4) that crosses into another tile is shown as missing. It does not keep a city out.

No administrative or national border is used.

**Which cities.** Every city in MODIS tile h24v05 that meets the limits above. They enter by this rule, not by choice. If two cities share more than half of the smaller countryside, only the larger city stays. The list is made with maps only and committed before any temperature is opened. It holds 15 cities; `docs/city_list.txt` shows every candidate and why it stayed or went.

## 3. Which pixels, days and years count

- **Pixel** *(seen)*: temperature present, and flagged with an error of 2 K or better (QC bits 0-1 are 00 or 01, and bits 6-7 are 00 or 01).
- **Impossible values:** pixels outside 200 to 360 K are dropped and counted. If they are more than 1% of all valid pixels of one satellite and time of day, the tool stops.
- **Day** *(seen)*: at least 80% of the city cells **and** 80% of the countryside cells have a valid pixel.
- **Year:** at least 10 days.
- **Result:** at least 6 of the 7 years.

## 4. The number

- Day value = mean of city cells minus mean of countryside cells.
- Year value = median of its day values.
- Result = mean of the year values.
- Terra and Aqua are never combined. Day and night are never combined.
- If all year values of a result are identical, the tool stops: that is a data fault. The filter effect below is the exception: it is exactly 0 when the filter drops nothing.

**The conventional test**, shown for comparison: a 95% t-interval across years. The city is "conventionally clear" if the interval does not include zero. This is how a difference is often tested. It does not ask how much rural places differ.

**Sensitivity.** The same number with one choice changed at a time. These never vote and never change the verdict. If any has the opposite sign, the report says SIGN CHANGES and names it.
- City cells at least 25%, and at least 80%, built-up.
- Countryside of at least 70% cropland instead of the built-up rule; countryside at 5 to 20 km.
- Countryside to the north, east, south and west only (quarters, by bearing from the middle of the city).
- The strict filter: only pixels with QC bits 0-1 equal to 00. The city then needs only 10 cells on a day, not 80%, because this filter removes most of a city *(seen)*. The countryside still needs 80%.

**Filter effect** = primary minus strict, on days when both exist, then the same year and result rules. It shows what the filter does. The filter also changes *which* cells are measured, so this is not a pure measure of error.

## 5. Background places and verdict

*(Added on 29 December 2026: section 7 of that date adds one condition for background places. At most 12 cities can count since then.)*

**Places.** Move the city's shape, without turning it, in steps of 5 km up to 100 km. Each place gets its **own** countryside by the rules of section 2, with its own median height. A place is used if:
- all its cells lie in the MODIS tile, and at least 90% of them are rural (under 10% built-up, under 10% water, within 100 m of the place's median height);
- at least 80% of its 10 to 30 km surroundings lie in the tile;
- it has at least 300 countryside cells.

Its value is found by the rules of sections 3 and 4, exactly as for the city.

**Background range** = M ± t(0.975, m-1) x s x sqrt(1 + 1/m). M and s are the mean and standard deviation of all place values. m is the number of places that do not overlap, picked from the nearest outwards.

In a test on rural land near Lahore on the 11 seen days, this range gave 5 to 6% false alarms at night and 0 to 8% by day, for city shapes from 30 to 493 cells. The lowest-to-highest range used before gave 1 to 15% at night, depending on the size.

| Verdict | When |
|---|---|
| INSUFFICIENT DATA | No primary result, or fewer than 10 separate places |
| NOT DISTINGUISHABLE | The result is inside the background range |
| WARMER / COOLER | The result is above / below the range |

NOT DISTINGUISHABLE means "cannot tell", not "no heat island". The range is always printed beside it, so the reader sees how large a difference would have been needed.

**Known limits**
- About 1 test in 20 is a false alarm. 15 cities make 60 tests, so expect about 3 by chance.
- The test treats the city's position as one more place in the same landscape. Cities are not placed at random: many stand by rivers or on the best soil.
- Clear-sky days only.

## 6. Three claims, written before looking

*(Added on 29 December 2026: section 7 of that date puts a check before the claims. H1 is no longer the test of the tool.)*

Lahore was seen, so it is left out of all counts. A city counts only if neither satellite gives INSUFFICIENT DATA for that time of day. The maps already show that Srinagar has no usable background place, so at most 13 cities can count.

| | Claim | It fails if |
|---|---|---|
| H1 | **Control.** At night, at least 80% of the cities are WARMER on both satellites | Fewer |
| H2 | By day, on each satellite, at least 75% of the cities that are conventionally clear are NOT DISTINGUISHABLE | Fewer, on either satellite |
| H3 | At night, in at least half of the cities, the filter effect is at least 1 K on both satellites in the same city | Fewer |

- NOT TESTED: H1 or H3 with fewer than 8 cities; H2 with fewer than 4 conventionally clear cities on either satellite. But if one satellite fails, H2 fails, even if the other is not tested.
- H1 is not a discovery. Published work already reports warm nights in 90% of India's urban areas (Kumar et al. 2017). If H1 fails, suspect the tool first.
- H2 is the main claim. It asks how often the usual test calls a difference clear when ordinary countryside shows the same. Simulated chance of holding, with assumed city effects of 0, 1, 2 and 3 K: about 83%, 69%, 29% and 4%.
- H3 counts a city only if the filter effect exists on both satellites.
- Cities share weather, and some share countryside. So only counts are given, with no p-value across cities.
- *(seen)*: the idea of the background test, the contrast between day and night, and the spread of rural places (about 0.27 K at night, 1.65 K by day). They came from land that Amritsar, Gujranwala and Sialkot share. No value for any city but Lahore was computed from those days.

## 7. Changes

**25 December 2026, before any test data was opened.** Sections 1 to 6 were rewritten. The old text is in commit `9ed5788`.

| Before | Now | Why |
|---|---|---|
| "Does the number survive when the method changes?" | "Is it bigger than what countryside shows?" | Already answered: Liu et al. 2024 compared a dozen methods in 104 arid cities |
| Lahore only, 2016-2026 | Every city in one tile, 2016-2022 | One city shows nothing general, and Lahore was already seen; satellite drift |
| Verdict from 13 definitions | Verdict from the background range only | The countrysides overlapped by up to 95%, so they were almost the same vote |
| Lowest-to-highest background range, against Lahore's countryside | t range, each place against its own countryside | False alarms depended on the size of the city |
| Stop if 1% of one day's pixels are impossible | Drop and count; stop at 1% of a whole series | One bad pixel on a cloudy day could stop the whole run |
| A city was left out if any sensitivity area crossed a tile edge (draft of the same day) | Only the main city and countryside decide | It broke the entry rule in section 2 and wrongly left out Dehradun |
| City map read at 40 m | Full 10 m | The 40 m version shows too much built-up land |
| Claims C1, C2, C3 | H1, H2, H3 | C1 and C2 had been seen for Lahore in 2020; C3 was only two values |

**25 December 2026. Milestone M2 approved by the owner.** Sections 1 to 6 are locked as they stand in commit `3bba006`.

**25 December 2026. Correction, not a change of rule.** Section 1 says that the study needs about 3.7 GB of temperatures. The headers of 42 files, spread over all years, give about 2.4 GB. The first estimate came from 11 clear days, and cloudy days make smaller files. No temperature was read. Files exist for every allowed day, for both satellites.

**28 December 2026. The run is on hold. Not a change of rule.** The owner decided to send the plan for peer review before any temperature is opened, as a Registered Report at Peer Community In Registered Reports. If reviewers ask for a change, it is logged here with the reason and committed before any study temperature is opened. If the plan is declined or stalled by 30 April 2027, the study runs under the rules as they then stand. Until one of the two happens, `cityheat run` is used only with `--masks-only`.

**28 December 2026. New simulation of the claims. Not a change of rule.** `scripts/claims_sensitivity.py` (made-up temperatures, committed before it was run) gives the chance that each claim holds; the output is in `docs/claims_sensitivity.txt`. For H2 it gives 94%, 84%, 42% and 6% for city effects of 0, 1, 2 and 3 K, where section 6 says about 83%, 69%, 29% and 4%. The assumptions differ, and both sets are guesses, so read these chances as rough.

**29 December 2026. The pilot is saved as a script. Not a change of rule.** The pilot numbers for Lahore came from a temporary script that was not kept in this repository. `scripts/pilot.py` calculates them again from the 11 seen days and the 220 km square that was seen, with the study's own code. It was committed before it was run, and its output goes to `docs/pilot.txt`. It also repeats the false-alarm test of section 5, now with the shapes of all 15 cities and with the rule of at least 10 separate places. The first test used 7 shapes from an earlier version of the map. If the new numbers differ from the ones written above, the new ones are quoted from then on, and the difference is noted here. No value is calculated for any city but Lahore, and no other day is opened.

**29 December 2026. What the pilot script gave (`docs/pilot.txt`). Two corrections, not a change of rule.**
- *Lahore.* The values and ranges are within 0.1 K of the ones first noted, and all four verdicts are the same.
- *False alarms.* Section 5 says 5 to 6% at night and 0 to 8% by day. Those were averages over both satellites. Each satellite by itself gives 2 to 23% at night and 0 to 7% by day. The 23% is Terra with the shape of Lahore (456 cells), where only 43 places could be judged and most of them overlap. The next largest shape (262 cells) gives 10% and 4% at night; the other 13 shapes give 4 to 7%. So the range may be too narrow at night for the largest cities. The rule stays, because Lahore does not count and one landscape on 11 days is too little to choose a better one.
- *Which land was seen.* Section 6 names Amritsar, Gujranwala and Sialkot. Checked with maps, the square also holds about 40% of the countryside of Faisalabad, Jalandhar and Jammu, and 2% of that of Ludhiana. No value for these cities was calculated.

**29 December 2026. An extra count for information, added before any study temperature was opened.** The counts behind H1, H2 and H3 are also given apart for the 7 cities named above and for the 6 cities with no seen land in their city or countryside (Rawalpindi-Islamabad, Chandigarh, Dehradun, Patiala, Sargodha, Hotan). The reason: a reader can then see whether a claim rests on land that was seen in the pilot. These counts never change a claim. Each group is too small to judge a claim by itself, so no HELD or FAILED is given.

**29 December 2026. How large a difference must be. Not a change of rule.** A verdict of NOT DISTINGUISHABLE says little without the size that would have stood out. The two ends of the background range are that size, so for every city with a range the report also gives the value minus each end of the range, whatever the verdict. That interval is the part of the difference that ordinary countryside does not explain. It leaves out zero exactly when the verdict is WARMER or COOLER, so it is not a new test. `scripts/detection_limit.py` (made-up temperatures, committed before it was run; output in `docs/detection_limit.txt`) shows what limits to expect and how often a true effect would be found.

**29 December 2026. Three more outputs for information, after a strict AI review of the plan paper. Not a change of rule.** Added before any study temperature was opened. None of them changes a verdict or a claim.
- *Places without a city.* For every city, satellite and time of day, the report counts how many background places the conventional test calls clearly different. These places have no city, so this shows directly how often that test is fooled by ordinary land. H2 shows it only indirectly: a wide background range makes H2 easier to hold.
- *May only and June only.* The result is also given for each month, with the same rules for days and years. Rice fields in Punjab are flooded from about the middle of June, on dates that changed between years, so the countryside may change within the season.
- *More cases for H2* in `scripts/claims_sensitivity.py`: city effects that differ more between cities (1.5 and 2.5 K). The simulation also gives the share of places without a city that the conventional test calls clear, under the assumed spreads.

**29 December 2026. TWO CHANGES OF RULE, approved by the owner before any study temperature was opened.** Both came from a strict AI review of the plan paper. The evidence is from maps and made-up temperatures only. This entry was committed before the code that uses it.

1. **Background places must have land like the city's (changes section 5).** A place is used only if, in addition to the rules of section 5:
   - its median height is within 100 m of the city's median height;
   - the mean cropland share of its countryside is within 20 percentage points of that of the city's countryside.

   *Why:* the old rule compared each place with its own height only. The test treats the city as one more place in the same landscape, and for two cities that was not true. Dehradun lies at 639 m, and none of its places is within 100 m of that. Its countryside is 6% cropland, but the middle value for its places is 72%. Hotan is an oasis with 39% cropland around it, and the middle value for its places is 10%. The limit of 100 m is the one already used for the countryside. The limit of 20 points is a judgement.

   *What it does:* counted on the maps, Dehradun keeps 0 separate places and will get INSUFFICIENT DATA, so at most 12 cities can count and not 13. The other cities that can count keep at least 11 separate places, and 10 are needed. Srinagar had no place under the old rule either. In the pilot square nothing changes, because the land around Lahore is even. The owner's prediction for Dehradun stays in the table and cannot be scored.

2. **A check comes before the claims (changes section 6).** CHECK: at night, city minus countryside is above 0 on both satellites in at least 80% of the cities that count at night. It needs at least 8 cities, like H1. If the check fails or cannot be tested, H2 and H3 are NOT INTERPRETED, whatever their counts. The counts are still reported.

   *Why:* H1 was meant to show that the tool works, but it also fails when the countryside is uneven, even with a perfect tool. Published studies found a positive difference at night in most Indian cities, so the sign is the better test of the tool. H1 stays as a claim, with the same limit.

**29 December 2026. After the second AI review. Not a change of rule.** Added before any study temperature was opened.
- *Seen land.* `docs/seen_land.txt` first counted a background place only if its shape touched the pilot square. The value of a place also uses its countryside, so now either one counts. The new numbers are higher: see that file.
- *Simulation.* In the first run under the new rules, a larger spread between cities was applied by night as well. The check then failed, and H2 and H3 looked weaker than they are. Now the spread changes only for the claim in question.
- *Pilot.* `docs/pilot.txt` is the same before and after the rule on similar land, because the rule removes no place around Lahore.
- *How the count of places without a city will be read.* It has no limit to pass. If a test that ignores the countryside were enough, it would call about 5% of these places clearly different. If H2 holds and the share is far above 5%, both say that the simple test is misled by ordinary land. If H2 holds and the share is near 5%, H2 holds only because the background range is wide, and nothing is concluded about the simple test. If H2 fails and the share is far above 5%, the simple test is misled by ordinary land, but most clear cities here still stand out.

**29 December 2026. A wrong sentence corrected, and two guards. Not a change of rule.** Added before any study temperature was opened.
- *Correction.* The last entry says that if H2 fails and the share is far above 5%, "most clear cities here still stand out". That is wrong. H2 needs 75%, so it already fails when more than a quarter of the clear cities stand out. The right reading: the simple test is misled by ordinary land, but more than a quarter of the clear cities still stand out.
- *No early look.* The tool refuses to measure a city of the study by itself until the study has run. Showing its areas with `--masks-only` is still allowed.
- *Known code.* The study does not start if the code is not in git or has changes that are not committed.

### Predictions before the run

Written by the owner, without AI, and committed before any temperature is downloaded. Each city is compared with the farmland 10 to 30 km around that same city, never with another city. For each city and time of day, one of: WARMER (the city's surface is warmer than that farmland, by more than ordinary countryside shows), COOLER (the same, but cooler) or CANNOT TELL (the difference is too small to stand out). A prediction is right only if both satellites give that verdict (CANNOT TELL stands for NOT DISTINGUISHABLE). Lahore is missing because it was already seen, and Srinagar because it has no background place. The confidence column is the owner's and is not scored. A first draft of the table, never committed, compared the cities with Lahore by mistake, so the owner redid it on 28 December 2026.

| City, against its own farmland | Day | Night | Confidence (day / night) |
|---|---|---|---|
| Rawalpindi-Islamabad | COOLER | WARMER | Low / Low |
| Faisalabad | CANNOT TELL | WARMER | Low / High |
| Ludhiana | CANNOT TELL | WARMER | Low / High |
| Gujranwala | CANNOT TELL | WARMER | Low / High |
| Amritsar | CANNOT TELL | WARMER | Low / High |
| Jalandhar | CANNOT TELL | WARMER | Low / High |
| Chandigarh | CANNOT TELL | WARMER | Low / Medium |
| Dehradun | WARMER | WARMER | Medium / Medium |
| Jammu | CANNOT TELL | WARMER | Low / High (was Medium) |
| Patiala | CANNOT TELL | WARMER | Low / High |
| Sialkot | CANNOT TELL | WARMER | Low / High |
| Sargodha | CANNOT TELL | WARMER | Low / Medium |
| Hotan | WARMER | WARMER | Medium (was High) / Low |
