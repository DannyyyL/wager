---
name: wager
description: Use Wager prediction markets to evaluate uncertain engineering decisions.
---

Open a market with wager_open when:

- A bug has two or more plausible subsystems or files.
- Two or more architectural choices are viable.
- Two consecutive fix attempts failed. Compare continuing with reverting and rethinking.
- A refactor touches over three files. Predict whether tests will pass on the first run.

Handle typos, boilerplate and deterministic changes directly.

Supply mutually exclusive options and an observable resolution criterion.
Include relevant focus files, workspace, domain and failure evidence.
Attach a git_diff_path or command_exit oracle when suitable.

Follow PROCEED by testing the leading option.
For DIAGNOSE, run the cheapest check distinguishing the competing claims.
For ASK_HUMAN_OR_EXPLORE, gather missing evidence.
For PROCEED_CAUTIOUSLY, verify assumptions early.

Call wager_resolve when tests pass, a fix lands or the user chooses.
Prefer auto_detect when an oracle applies. Void abandoned markets.
