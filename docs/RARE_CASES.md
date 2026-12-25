# Rare cases

Each row is an automatic test. The number is in the test's name. "Stop" means a clear error, never a guess. The last column is the milestone in which the test is written.

### Data
| # | Situation | Must happen | When |
|---|---|---|---|
| 1 | Download fails or times out | Stop, name the file | M2 |
| 2 | Satellite item has an empty date | Use the date in its ID | M2 |
| 3 | Same day delivered twice, or two versions | Keep the newest, count once | M2 |
| 4 | A day is missing | Counted as missing, listed | M2 |
| 5 | Fill value 0 | Never becomes 0 K or -273 °C | M2 |
| 6 | Scale factor skipped | Test fails (values outside 200-360 K) | M2 |
| 7 | Settings changed but old saved files exist | Old files not reused | M2 |
| 8 | Download would pass 2 GB | Stop and ask | M2 |
| 9 | One satellite has ended (Terra, 1 December 2026) | Other one still reported, gap labelled | M2 |
| 10 | Aqua stops during May-June 2027 | Forecast marked VOID | M5 |
| 11 | City map returns 2020 and 2021 versions together | Use 2021 only | M2 |
| 12 | One of the 11 already seen days gets in | Stop | M2 |

### Clouds and quality
| # | Situation | Must happen | When |
|---|---|---|---|
| 13 | Whole season cloudy | INSUFFICIENT DATA | M2 |
| 14 | City flagged bad, countryside clean | INSUFFICIENT DATA | M2 |
| 15 | Half the city under cloud, warm centre | That day is dropped | M2 |
| 16 | Exactly 80%, and just under | Counts; does not count | M2 |
| 17 | Only 7 good years | INSUFFICIENT DATA | M2 |
| 18 | One definition has no valid days | Shown as missing, not as 0 | M2 |

### Map shapes
| # | Situation | Must happen | When |
|---|---|---|---|
| 19 | City and countryside swapped | Sign flips, test fails | M2 |
| 20 | No built-up group near the point | Stop, suggest checking coordinates | M2 |
| 21 | Two groups of equal size | Pick the one nearest the point | M2 |
| 22 | Cells touching only at corners | Count as connected | M2 |
| 23 | City under 30 cells | INSUFFICIENT DATA | M2 |
| 24 | Another town inside the ring | Its cells are removed | M2 |
| 25 | Sea, river or lake in the ring | Water cells are removed | M2 |
| 26 | Mountains in the ring | Height rule; share removed is printed | M2 |
| 27 | No cropland in the ring (Quetta) | That definition missing, others continue | M2 |
| 28 | City crosses two satellite tiles | Stop with "not supported yet" in v0.1 | M2 |
| 29 | City near the edge of a UTM zone | Areas correct within 1% | M4 |
| 30 | Southern half of the world | Correct zone, or a clear stop | M4 |

### Statistics and verdict
| # | Situation | Must happen | When |
|---|---|---|---|
| 31 | Planted +2.00 K and -2.00 K | 2.00 ± 0.01, WARMER; COOLER | M2 |
| 32 | Planted 0 | WARMER or COOLER in under 5% of 1,000 tries | M2 |
| 33 | One extreme night | Year value moves less than 0.1 K | M2 |
| 34 | All years identical | Stop: this is a data fault | M2 |
| 35 | One odd definition out of 13 | MOSTLY WARMER, not DEPENDS | M2 |
| 36 | Three directions point the other way | DEPENDS ON DEFINITION | M2 |
| 37 | Terra and Aqua disagree | Two verdicts, never an average | M2 |
| 38 | No place for the background check, or under 10 | Capped at MOSTLY, count printed | M2 |
| 39 | Values rise year after year | Warning; forecast range noted as too narrow | M5 |
| 40 | 80% forecast range on fake data | Covers 78-82% of 20,000 tries | M5 |

### Output and safety
| # | Situation | Must happen | When |
|---|---|---|---|
| 41 | Someone types a number into the README | `check_numbers.py` fails | M4 |
| 42 | Missing value in a table | Printed as "missing", never 0 | M2 |
| 43 | Text says "air temperature" or "felt" about a result | Check fails | M4 |
| 44 | Run twice | Same numbers | M2 |
| 45 | `.gpkg`, a path on a private computer or a file over 1 MB is committed | Check fails before push | M2 |
