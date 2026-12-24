"""Public demo metadata and open educational content. No private paths or materials."""

from services import library as lib
from services.common import db

LICENSE = "Pat Morin · Open Data Structures (Java) · CC BY 2.5 Canada · 中文改写 · https://creativecommons.org/licenses/by/2.5/ca/"
BOOK = "https://opendatastructures.org/ods-java/"


def put(c, course, title, kind, pages, source):
    existing = c.execute(
        "SELECT id,ver,source,state,raw IS NULL AS seeded FROM docs WHERE course=? AND title=? AND kind=? AND owner='' ORDER BY ver DESC LIMIT 1",
        (course, title, kind),
    ).fetchone()
    if existing:
        if (
            existing["state"] != "live"
            or existing["ver"] != 1
            or existing["source"] != source
            or not existing["seeded"]
        ):
            return
        key = existing["id"]
    else:
        key = lib.insert(c, course, title, kind, source=source, state="live")
        lib.index(c, key, pages)
    if kind != "公开习题":
        return
    for (loc, body), (answer, why) in zip(pages, PRACTICE[course], strict=True):
        row = c.execute(
            "SELECT id FROM pages WHERE doc=? AND loc=? AND body=?", (key, loc, body)
        ).fetchone()
        if not row:
            continue
        c.execute(
            "INSERT OR IGNORE INTO solutions VALUES(?,?,?,?)",
            (row[0], "思考题", answer, why),
        )
        if course in CONCEPTS:
            c.execute(
                "INSERT OR IGNORE INTO review_cards VALUES(?,?,?)",
                (row[0], *CONCEPTS[course]),
            )


CONCEPTS = {
    "ml": (
        "平均绝对误差和均方误差如何衡量预测偏差？",
        "平均绝对误差把每个误差取绝对值后求平均，均方误差则先平方再求平均。两者都能避免正负误差相互抵消。\n例如，某个样本的误差从 2 增加到 4，绝对误差从 2 增至 4，平方误差从 4 增至 16。因此选损失函数时要考虑大偏差的影响。",
    ),
    "io": (
        "物联网设备怎样从感知环境到改变环境？",
        "传感器把环境变化转换为可读取的信号，控制器依据规则作出判断，执行器把指令转成实际动作。\n例如，光照传感器把亮度送给控制器。亮度低于设定值时，控制器向开关发出开灯指令。",
    ),
    "hw": (
        "怎样从逻辑与推导与非门的输出？",
        "先对两个输入执行逻辑与，再把结果取反，就得到与非门的输出。\n例如，输入 1 和 0 时，逻辑与的结果是 0，取反后输出 1。只有两个输入同时为 1，输出才是 0。",
    ),
    "et": (
        "设计应用时，如何判断一项数据请求是否必要？",
        "先明确用户正在完成的任务，再判断缺少该数据能否完成任务，以及能否通过范围更小或持续时间更短的授权实现。\n例如，上传一张头像只需要用户选中的图片。使用系统文件选择器就能完成任务，无需长期读取整个相册。",
    ),
}


# Explanations are stored separately from searchable source text.
PRACTICE = {
    "ds": [
        (
            "清空移位后原末尾的槽位 a[n]。",
            "有效下标为 0 到 n−1。多余的强引用可能让已经移除的对象继续存活。扩缩容时也要检查新数组里的引用。",
        ),
        (
            "先确保容量足够，再将原后缀整体右移 |c| 位，最后依次写入集合元素。",
            "逐个插入会反复搬移同一后缀。批量插入只搬一次，移动重叠区域时应从右向左复制。",
        ),
    ],
    "cc": [
        (
            "5 GiB 和 6 GiB 的节点可进入评分环节，无法唯一确定最终节点。",
            "2 GiB 低于 4 GiB 的请求量。过滤只决定资格，最终次序还取决于评分策略。",
        )
    ],
    "ml": [
        (
            "两组的平均绝对误差均为 1，均方误差依次为 1 和 3。",
            "第二组的平方和为 9，除以 3 得到 3。平方运算放大了单个大误差的影响。",
        )
    ],
    "io": [
        (
            "湿度传感器 → 控制器 → 喷雾阀。",
            "传感器将湿度转为信号，控制器与设定值比较，执行器按指令开关阀门。",
        )
    ],
    "hw": [
        (
            "两端接同一输入时，0 → 1，1 → 0。先算 T = NAND(A,B)，再算 NAND(T,T)，即得逻辑与。",
            "第二个门将第一个门的输出取反。输入 00、01、10、11 的输出依次为 0、0、0、1。",
        )
    ],
    "et": [
        (
            "无需通讯录或照片。允许手选起点，只有选择当前位置时才请求一次定位。",
            "在设备上计算路线即可减少位置传输，无需持续收集实时位置。",
        )
    ],
}


def seed():
    lib.setup()
    with db("catalog", True) as c:
        lib.initialize(c)
        put(
            c,
            "ds",
            "Open Data Structures · 数组队列节选",
            "电子教材",
            [
                (
                    "§2.3 · 1",
                    "队列（Queue）采用先进先出（FIFO）次序。调用 add(x) 加入的元素，按相同次序通过 remove() 取出。",
                ),
                (
                    "§2.3 · 2",
                    "数组栈并不适合直接实现队列。若在一端添加、另一端移除，必有一种操作发生在数组头部，可能要移动许多元素。",
                ),
                (
                    "§2.3 · 3",
                    "数组队列使用循环下标记录队首，避免每次取出元素都移动其余元素。",
                ),
            ],
            LICENSE + " · " + BOOK + "2_3_ArrayQueue_Array_Based_.html",
        )
        put(
            c,
            "ds",
            "Open Data Structures · 数组表练习",
            "公开习题",
            [
                (
                    "练习 2.1",
                    "第一次执行 ArrayStack.remove(i) 后，底层数组仍保留 n+1 个非空值，逻辑长度却只有 n。找出多出的引用，并解释它对 Java 内存回收的影响。",
                ),
                (
                    "练习 2.2",
                    "在位置 i 批量插入集合 c 的元素时，重复调用单元素插入会发生哪些不必要的移动？如何减少移动次数？",
                ),
            ],
            LICENSE + " · " + BOOK + "2_7_Discussion_Exercises.html",
        )
        for code, title, reference, url, exercise in [
            (
                "cc",
                "容器调度与资源约束",
                "Kubernetes 文档 · Kubernetes 调度器",
                "https://kubernetes.io/zh-cn/docs/concepts/scheduling-eviction/kube-scheduler/",
                "调度器会先过滤不符合要求的节点，再对可行节点评分。某个 Pod 需要 4 GiB 内存，三个节点可分配内存分别为 2、5、6 GiB。若只考虑内存，哪些节点能进入评分环节？能否仅凭这些数据确定最终选择？",
            ),
            (
                "ml",
                "线性回归与损失函数",
                "Google 机器学习速成课程 · Linear regression: Loss",
                "https://developers.google.com/machine-learning/crash-course/linear-regression/loss",
                "平均绝对误差取各样本误差绝对值的平均数，均方误差取误差平方的平均数。两组残差分别是 [1, 1, 1] 和 [0, 0, 3]。计算两种损失，说明哪一种对较大的单次偏差更敏感。",
            ),
            (
                "io",
                "传感器与执行器",
                "Microsoft · IoT for Beginners · Introduction to IoT",
                "https://github.com/microsoft/IoT-For-Beginners/tree/main/1-getting-started/lessons/1-introduction-to-iot",
                "传感器采集环境信息，执行器改变设备或环境的状态。温室控制器根据空气湿度决定是否开启喷雾阀。请指出传感器和执行器各是什么，并画出一次采样到执行的信号路径。",
            ),
            (
                "hw",
                "从与非门构造逻辑电路",
                "Nand to Tetris · Project 1: Boolean Logic",
                "https://www.nand2tetris.org/project01",
                "与非门仅在两个输入均为 1 时输出 0。将两输入端连接到同一信号，列出真值表。再用所得电路和一个与非门实现逻辑与，并枚举验证四种输入。",
            ),
            (
                "et",
                "个人数据最小化",
                "W3C · Privacy Principles §2.2",
                "https://www.w3.org/TR/privacy-principles/#data-minimization",
                "数据最小化原则要求限制传输数据的范围。校园地图仅需提供楼宇导航，却请求访问通讯录、实时位置及全部照片。逐项说明这些权限是否必要，并提出一种减少位置信息传输的交互方案。",
            ),
        ]:
            put(
                c,
                code,
                title + " · 应用练习",
                "公开习题",
                [("第 1 题", exercise)],
                "依据公开材料自编 · " + reference + " · " + url,
            )

        c.execute(
            """INSERT OR IGNORE INTO review_cards SELECT p.id,?,? FROM pages p JOIN docs d ON p.doc=d.id
        WHERE d.course='ds' AND d.owner='' AND d.state='live' AND d.ver=1 AND d.source=? AND p.loc='§2.3 · 1'""",
            (
                "队列中的元素按什么顺序取出？",
                "普通队列遵循先进先出原则。新元素从队尾加入，取出时从队首开始。\n例如，依次加入 A、B、C 后，第一次取出的是 A。此时 B 在队首，再加入 D 也不会改变 B 的位置。",
                LICENSE + " · " + BOOK + "2_3_ArrayQueue_Array_Based_.html",
            ),
        )


if __name__ == "__main__":
    from tools.materials import optional_install

    optional_install()
    seed()
