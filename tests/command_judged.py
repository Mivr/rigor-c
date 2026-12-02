"""Which of the judges' own cases the commands replay. Every one gives the commands some 2,500 cases, of which most end like another
one. `command_judged.json` names those kept for each group: chosen one by one, the one with the most that is new first, until every
branch of the C and every finding, message and exit code that all of them reach is reached. The judges replay all of them
(`differential.py`), and the random inputs of `command_fuzz.py` start from all of them."""

import json
import os

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "command_judged.json"), encoding="utf-8") as handle:
    KEPT = json.load(handle)


def kept(group, found):
    """The cases of FOUND, {"judged-" + name: case}, that GROUP replays."""
    return {"judged-" + name: found["judged-" + name] for name in KEPT[group]}
