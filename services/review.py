import json
import re
from collections import OrderedDict


def question_title(text):
    """Trim conversational wrappers for display without editing the original task."""
    title = re.sub(
        r"^(?:你好[，,！!\s]*)?(?:请问(?:一下)?|想问一下|我想问一下|麻烦问一下)[，,：:\s]*",
        "",
        text.strip(),
    )
    return title.strip() or text


def question_key(text):
    # Match phrasing, not keyword overlap. Keep negations, numbers and operators.
    key = re.sub(r"\s+", " ", question_title(text)).rstrip("？?。！! ").strip()
    key = re.sub(r"(?<=[一-龥]) +(?=[一-龥])", "", key)
    key = re.sub(r"(?:包括|包含|涵盖|有)(?:哪些|什么)内容(?:呢)?$", "包括哪些内容", key)
    if key.startswith("什么是") and len(key) > 3:
        key = key[3:] + "是什么"
    return key or text


def group_questions(items, grades):
    """History is newest first. Keep the answer and its own sources together."""
    # Resolve parents oldest first. A retry shares the original question's count.
    roots = {}
    groups = OrderedDict()
    for t in reversed(items):
        parent = t["parent"]
        prior = roots.get(parent)
        root = prior if prior and prior["question"] == t["question"] else t
        roots[t["id"]] = root
        # Do not combine identical follow-ups to unrelated questions.
        key = (root["parent"], question_key(root["question"]))
        groups.setdefault(key, []).append(t)
        # Keep groups in order of their most recent answer.
        groups.move_to_end(key)

    result = []
    representative = {}
    for (parent, _), questions in reversed(groups.items()):
        latest = questions[-1]
        runs = [grades[q["id"]] for q in questions if q["id"] in grades]
        for q in questions:
            representative[q["id"]] = latest["id"]
        result.append(
            dict(
                latest,
                question=question_title(latest["question"]),
                ask_count=len({roots[q["id"]]["id"] for q in questions}),
                grades=json.loads(max(runs)[2]) if runs else [],
                parent=parent,
            )
        )
    for item in result:
        item["parent"] = representative.get(item["parent"], item["parent"])
    return result
