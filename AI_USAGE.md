# AI use

## M2, 25 December 2026: rules and tested core
- **Tool:** Claude Code (Claude Opus 5.6).
- **What it did:** wrote `DECISIONS.md` from a plan the owner had accepted, the code, the tests and the documents.
- **Second version, same day:** the owner asked for a second AI agent to argue that the project was worthless. It showed that the first question was already answered in published work, that the verdict rule was weak, and that 45 of 59 deliberate errors in the code went unnoticed by the tests. The question, the rules, the city list, the claims, the code and the tests were rewritten. In its last check the agent found that the list wrongly left out Dehradun; that was fixed before the commit.
- **Breakage test of the second version:** the tests noticed all but 3 of about 120 deliberate errors. A test was added for each of the 3, and each now fails on its error.
- **Data opened:** maps, and temperatures for 15 to 25 May 2020 around Lahore only (already seen).
- **What the owner did:** accepted the first plan, chose the account, name and public email, asked for the attack and told the AI to follow the plan that came out of it. Approved M2 on 25 December 2026.

## M3, preparation, 25 December 2026
- **Tool:** Claude Code (Claude Opus 5.6).
- **What it did:** checked names and headers of the files for the run, corrected the download size, and prepared an empty table for the owner's predictions. No temperature was read.
- **What the owner did:** wrote the 13 predictions, by the owner's own statement without AI. The AI only copied them into the table.

## M3, preparation, 28 December 2026
- **Tool:** Claude Code (Claude Opus 5.6).
- **What it did:** checked the whole repository and fixed 8 weak points, each with a test where it could be tested. None changes a rule or a calculation. The main ones: a run says how many images it found, never replaces an earlier result, and lists what the result was made from. No temperature was read.
- **Afterwards:** two AI reviews of these fixes found 4 more weak points in how a run starts and saves. They were fixed, each with a test.
- **What the owner did:** read the list and approved all 8 fixes, put the run on hold, and asked for the 4 further fixes.
- **Later the same day:** the AI wrote and ran a simulation of how likely each claim is to hold, with made-up temperatures only. The owner asked for it.

## M3, preparation, 29 December 2026
- **Tool:** Claude Code (Claude Opus 5.6), with four AI helpers that read official web pages.
- **What it did:** looked up the rules of PCI Registered Reports, Zenodo and JOSS, reviewed how the code is organised, and wrote the contribution guide, the change log and the citation file. No code changed and no temperature was read.
- **What the owner did:** asked for the plan and the review.
- **Later the same day:** the AI saved the pilot calculation as a script and ran it on the 11 days already seen, corrected two statements about the pilot in `DECISIONS.md`, simulated how large a difference must be to stand out (made-up temperatures only), and added two things to the report: the size of the effect that each verdict leaves possible, and separate counts for cities whose land was and was not seen. No verdict or claim rule changed.
- **What the owner did:** agreed to the pilot script and asked for these weak points to be made stronger. Has not yet checked the changes.

## Strict AI review of the plan paper, 29 December 2026
- **Tool:** Claude Code (Claude Opus 5.6). A separate AI agent played the reviewers of PCI Registered Reports and tried to have the paper rejected.
- **What it did:** the reviewer found no fault that ends the study, but two that needed a change of rule: background places on land unlike the city's, and H1 used as a test of the tool. The AI confirmed both on maps and with made-up temperatures, wrote the changes into `DECISIONS.md` section 7, committed them, and only then changed the code and tests. It also added three outputs for information, a simple guide (`docs/HOW_IT_WORKS.md`) and scripts that save every number the paper quotes. No study temperature was read.
- **What the owner did:** asked for the review and approved both changes of rule. Has not yet checked the code.
- **Second round, same day:** the reviewer checked the fixes and a code review followed. They found two more errors by the AI: a simulation in which a larger spread by day also broke the check at night, and a count of seen land that ignored the countryside of the background places. Both were fixed, each with a test, and the numbers in the paper were corrected.
