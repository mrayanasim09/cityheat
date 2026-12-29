# Changes

The rules of the study have their own list of changes, in section 7 of [DECISIONS.md](DECISIONS.md).

## 0.0.3 (not released yet)

- A city of the study cannot be measured by itself before the study has run.
- The study does not start on code that is not in git or has changes that are not committed.
- Two processes can save the same map at the same time.
- An empty list of cities, a place at the 180 degree line and a cache that cannot be written now stop with a clear message.
- The check for private files looks at the history in one step and is much faster.

## 0.0.2 (29 December 2026)

- Tests whether a city stands out from ordinary countryside, for 15 cities chosen by a rule. The first version asked another question, about Lahore only.
- The study stops before opening any temperature if an image is missing.
- A run never replaces an earlier result. The result lists its images, the code version and the library versions.
- A simulation shows how likely each claim is to hold (`scripts/claims_sensitivity.py`).
- No results yet: the study is on hold until its plan has been reviewed.
