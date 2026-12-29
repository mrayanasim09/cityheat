# Rare cases

Each row is an automatic test, and most test names hold the row number. "Stop" means a clear error, never a guess. The last column is the milestone in which the test is written. Rows marked * changed with the rules on 25 December 2026 (DECISIONS.md section 7).

### Data
| # | Situation | Must happen | When |
|---|---|---|---|
| 1 | Download or search fails or times out | Stop, name the file, save nothing | M2 |
| 2 | Satellite item has an empty date | Use the date in its ID | M2 |
| 3 | Same day delivered twice, or two versions | Keep the newest, count once | M2 |
| 4 | A day is missing | One city: counted as missing, listed. The whole study: stop before any temperature is opened | M2 |
| 5 | Fill value 0 | Never becomes 0 K or -273 °C, also through the real file reader | M2 |
| 6 | Scale factor skipped | Stop | M2 |
| 7* | Map settings changed but old saved maps exist | Old maps not reused. Saved temperatures are raw whole tiles, so settings cannot make them old | M2 |
| 8 | Download would pass 2 GB | Stop before it starts, and again if the estimate was too low | M2 |
| 9 | One satellite ends | Other one still reported, missing days listed | M2 |
| 10* | A file is not the tile its name says | Stop | M2 |
| 11 | City map returns 2020 and 2021 versions together | Use 2021 only | M2 |
| 12 | One of the 11 already seen days gets in, for any city | Stop | M2 |

### Clouds and quality
| # | Situation | Must happen | When |
|---|---|---|---|
| 13 | Whole season cloudy | INSUFFICIENT DATA | M2 |
| 14 | City flagged bad, countryside clean | INSUFFICIENT DATA | M2 |
| 15 | Half the city, or half the countryside, under cloud | That day is dropped | M2 |
| 16 | Exactly 80%, and just under | Counts; does not count | M2 |
| 17* | Only 5 good years | INSUFFICIENT DATA | M2 |
| 18 | One sensitivity choice has no valid days | Shown as missing, not as 0 | M2 |

### Map shapes
| # | Situation | Must happen | When |
|---|---|---|---|
| 19 | City and countryside swapped | Sign flips, tests fail | M2 |
| 20 | No built-up group near the point | Stop, suggest checking coordinates | M2 |
| 21 | Two groups of equal size | Pick the one nearest the point | M2 |
| 22 | Cells touching only at corners | Count as connected | M2 |
| 23 | City under 30 cells | INSUFFICIENT DATA | M2 |
| 24 | Another town inside the countryside | Its cells are removed | M2 |
| 25 | River or lake in the countryside | Water cells are removed | M2 |
| 26 | Mountains around the city | Height rule; share removed is printed | M2 |
| 27 | No cropland around the city | That choice missing, others continue | M2 |
| 28* | City or its countryside crosses two satellite tiles | Stop with "not supported yet". If only a sensitivity area crosses, that one is missing | M2 |
| 29 | City near the edge of a UTM zone | Areas correct within 1% | M4 |
| 30 | Southern half of the world | Correct zone and tile | M2 |

### Statistics and verdict
| # | Situation | Must happen | When |
|---|---|---|---|
| 31 | Planted +2 K, -2 K | Found within 0.02 K, WARMER; COOLER | M2 |
| 32* | Planted 0 | NOT DISTINGUISHABLE | M2 |
| 33 | One extreme night | Year value moves less than 0.1 K | M2 |
| 34 | All years identical | Stop: this is a data fault | M2 |
| 35* | City clearly warmer in every year, but farmland differs just as much | Conventionally clear, yet NOT DISTINGUISHABLE | M2 |
| 36* | One direction gives the opposite sign | Named under SIGN CHANGES, verdict unchanged | M2 |
| 37 | Terra and Aqua disagree | Two verdicts, never an average | M2 |
| 38* | Fewer than 10 separate background places | INSUFFICIENT DATA, value still shown | M2 |
| 39* | Temperature slopes steadily across the region | Range does not widen | M2 |
| 40* | 700 random landscapes without a city effect, for a small and a large city | 3 to 8% false alarms | M2 |

### Output and safety
| # | Situation | Must happen | When |
|---|---|---|---|
| 41 | Someone types a result into the README | `check_numbers.py` fails | M4 |
| 42 | Missing value in a table | Printed as "missing", never 0 | M2 |
| 43 | Text says "air temperature" or "felt" about a result | Check fails | M4 |
| 44 | Run twice | Same numbers | M2 |
| 45 | A private file type (such as `.gpkg`, `.pdf`, `.env` or `.key`), a path on a private computer or a file over 1 MB is committed | Check fails before push | M2 |
| 46 | Someone measures a study city by itself before the study has run | Stops before the catalog is opened | M3 |
| 47 | The study is started on code that is not committed | Stops before the catalog is opened | M3 |
