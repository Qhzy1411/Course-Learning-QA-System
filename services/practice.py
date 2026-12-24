"""Five evidence-bound tasks. Subjective responses are graded by the learner."""

import re

from .common import digest, require


def outline(pages):
    """Prefer page-specific study questions. Never turn diagram labels into prose."""
    fields = ("id", "loc", "prompt", "summary")
    cards = [
        {k: p[k] for k in fields} for p in pages if p.get("prompt") and p.get("summary")
    ]
    if cards:
        return cards
    seen = set()
    for p in pages:
        text = p["text"].strip()
        lines = [s.strip(" •✓·➢▶▪\t") for s in text.splitlines() if s.strip()]
        if not lines:
            continue
        title = re.sub(r"^(?:#+|[\d.]+)\s*", "", lines[0])
        if (
            not re.fullmatch(
                r"[一-龥a-zA-Z][一-龥a-zA-Z0-9 /、（）()_-]{1,29}[？?]?", title
            )
            or title in seen
        ):
            continue
        sentences = []
        for line in lines[1:]:
            for sentence in re.findall(r"[^。！？]+。", line):
                sentence = sentence.strip()
                if (
                    14 <= len(sentence) <= 180
                    and re.search(
                        "是|指|可以|需要|能够|用于|通过|采用|表示|包括|称为|导致|例如|因此|如果|使用|提供|实现|避免|当|则|会在|必须|应当",
                        sentence,
                    )
                    and not re.search(
                        r"@|https?:|[◆■]|版权|本章|如图|如下|^图\d", sentence
                    )
                    and sentence not in sentences
                ):
                    sentences.append(sentence)
        if len(sentences) < 2:
            continue
        seen.add(title)
        prompt = title if title.endswith(("？", "?")) else f"如何理解{title}？"
        cards.append(
            dict(
                id=p["id"],
                loc=p["loc"],
                prompt=prompt,
                summary="\n".join(sentences[:3]),
            )
        )
    n = min(10, len(cards))
    return [cards[i * len(cards) // n] for i in range(n)]


def make(t):
    require(
        t["state"] == "answered" and not t.get("stale"), "只有当前有据回答可练习", 409
    )
    refs = t["refs"]
    ids = re.findall(r"\[(\d+)\]", t["answer"])
    ref = refs[int(ids[0]) - 1]
    lines = [
        x.strip(" •✓\t")
        for x in re.split(r"[。\n；]", ref["text"])
        if 10 <= len(x.strip()) <= 130
    ]
    sentence = max(
        lines,
        key=lambda x: (
            sum(
                w in x
                for w in [
                    t["question"][i : i + 2] for i in range(len(t["question"]) - 1)
                ]
            ),
            len(x),
        ),
        default=ref["text"][:100],
    )
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9_-]{2,}|[\u4e00-\u9fa5]{2,}", sentence)
    require(words, "该片段不足以出题", 422)
    match = max(words, key=lambda x: min(8, len(x)))
    term = match if match.isascii() or len(match) <= 6 else match[:4]
    common = re.findall(
        r"先进先出|资源管理|容器编排|调度算法|边界值|等价类|边界|队列|需求分析|软件需求|虚拟机|二分查找|时间复杂度|资源分配|网络时延|动态规划|操作系统",
        sentence,
    )
    if common:
        term = common[0]
    title = ref["title"]
    choices = [title, "只有个人问答记录，找不到课程依据", "与本课无关的通知"]
    for other in refs:
        if other["title"] not in choices and sentence not in other["text"]:
            choices[1] = other["title"]
            break
    offset = int(digest(t["id"])[0], 16) % 3
    choices = choices[offset:] + choices[:offset]
    items = [
        ("选择", "以下哪份资料是这段引文的出处？「" + sentence + "」", choices, title),
        ("填空", "按原文补全关键内容。" + sentence.replace(term, "____"), [], term),
        (
            "辨析",
            "仅凭这条引文，能否把原结论推广到所有场景？请说明你需要核实的条件。",
            [],
            "先检查研究对象、适用范围和例外情况。原文能直接支持的是「"
            + sentence
            + "」。",
        ),
        (
            "问答",
            "用自己的话回答原问题，并指出直接支持这个回答的原句。",
            [],
            t["answer"],
        ),
        (
            "迁移",
            "如果换到另一门课，哪些原理可以继续使用，哪些条件必须重新核对？请设计一个例子。",
            [],
            "区分通用原理与当前材料的限定条件，说明新例子与原问题的差异，再核对「"
            + sentence
            + "」。",
        ),
    ]
    if (
        "容器编排" in ref["text"]
        and "调度" in ref["text"]
        and "资源管理" in ref["text"]
    ):
        items[0] = (
            "选择",
            "集群需要为新容器安排运行节点，最直接涉及哪项编排能力？",
            ["健康检查", "调度", "服务发现"],
            "调度",
        )
        items[1] = ("填空", "支持应用程序的容器的部署和组织称为____。", [], "容器编排")
        items[2] = (
            "辨析",
            "编排平台能调度容器，所以一定使用操作系统的时间片轮转算法。这个推断成立吗？",
            [],
            "不成立。两者都需要分配资源，但编排能力清单没有规定具体算法。",
        )
        items[4] = (
            "迁移",
            "某个容器出现故障，系统要先识别故障，再为替代容器安排节点。各涉及哪种编排能力？",
            [],
            "健康检查用于识别异常，调度负责安排运行位置。",
        )
    if "边界值分析" in ref["text"] and "边界附近" in ref["text"]:
        items[0] = (
            "选择",
            "整数输入范围为 1 至 100，哪组数据最适合检查上限？",
            ["1、2、3", "49、50、51", "99、100、101"],
            "99、100、101",
        )
        items[1] = (
            "填空",
            "围绕输入或输出数据的边界设计测试，这种方法称为____。",
            [],
            "边界值分析",
        )
        items[2] = (
            "辨析",
            "有效等价类内任取一个值就能充分检出边界错误吗？",
            [],
            "不能。等价类内部的值可能避开边界附近的错误。",
        )
        items[4] = (
            "迁移",
            "将输入范围改为 0 至 12 的整数，分别给出上下界附近的测试值。",
            [],
            "可取 −1、0、1 和 11、12、13，关注端点及其两侧。",
        )
    if "先进先出" in ref["text"] and "队列" in ref["text"]:
        items[0] = (
            "选择",
            "空队列依次加入 A、B、C，第一次移除的元素是哪个？",
            ["C", "A", "B"],
            "A",
        )
        items[1] = ("填空", "普通队列遵循____原则（填写四个汉字）。", [], "先进先出")
        items[2] = (
            "辨析",
            "最后入队的元素总会最先出队。请用两个元素验证。",
            [],
            "不成立。A、B 依次加入，先取出 A。",
        )
        items[4] = (
            "迁移",
            "打印机按普通队列调度。先收到 A、B，完成 A 后又收到 C，接下来处理谁？",
            [],
            "B。它比 C 更早进入等待队列。",
        )
    return [
        {"kind": k, "title": q, "choices": v, "answer": a, "page": ref["page"]}
        for k, q, v, a in items
    ]
