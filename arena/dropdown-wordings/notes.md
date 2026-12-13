# Dropdown wordings (not uploaded to Arena)
Asked (12 Dec 2026): every dropdown from every portal, matched to About me answers, used by the filler.
Mode: Agent Mode (needs files and live web).
Parts: 1 collector (part-1-prompt.md) -> 2 matcher, wording lists, learning. Wiring into apply/apply.py stays local.
Plug: apply/wordings/; part 2 function: choose(fact_key, answer, options, label) -> (option or None, exact), like apply.best_option.
Held-back tests: held-back.json (14 diversity / "how did you hear" option lists left out of the zip; try them on part 2).
For part 1 review: run collect.py --limit on portals and companies Arena did not sample; compare with the live form by eye.
