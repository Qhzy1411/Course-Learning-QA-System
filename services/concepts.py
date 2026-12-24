"""An evidence graph. Every relationship comes from a current shared source."""

import re
from collections import defaultdict
from itertools import combinations
from .lessons import TERMS

TOPICS = """软件需求 需求分析 需求工程 功能需求 功能性需求 非功能需求 非功能性需求 质量需求 需求获取 需求变更 需求确认 需求跟踪 场景分析 可行性分析 用例图 数据流图 状态图 类图 架构设计 软件测试 单元测试 集成测试 黑盒测试 白盒测试 等价类 边界值分析 敏捷开发 设计模式 版本控制 内聚 耦合
云计算 云服务 容器编排 容器 虚拟化 虚拟机 负载均衡 资源分配 资源调度 调度 集群 分布式 进程 线程 并发 时间片 死锁 虚拟内存 存储管理 中断 缓存 寄存器 指令系统 流水线
计算机网络 路由 带宽 时延 拥塞控制 传输层 数据库 关系模型 范式 主键 索引 事务 并发控制 日志恢复
队列 先进先出 栈 后进先出 链表 数组 二叉树 哈希表 排序 递归 图遍历 深度优先 广度优先 时间复杂度 空间复杂度 动态规划 贪心算法 分治法 二分查找
图像处理 图像增强 傅里叶变换 频率域 灰度 直方图 滤波 边缘检测 卷积 机器学习 分类 回归 训练集 测试集 过拟合 神经网络 损失函数 梯度下降
自动机 正规文法 正规表达式 正则表达式 上下文无关文法 有限状态 确定性 对象 封装 继承 多态 异常处理 接口 传感器 物联网 隐私保护 数据最小化 逻辑门 组合逻辑 数据结构 TCP IP HTTP SQL CPU IaaS PaaS SaaS Kubernetes Docker""".split()
TOPICS = sorted(set(TOPICS) | TERMS)
PATTERN = re.compile(
    "|".join(
        (r"(?<![a-zA-Z0-9])" + x + r"(?![a-zA-Z0-9])" if x.isascii() else x)
        for x in sorted(TOPICS, key=len, reverse=True)
    ),
    re.I,
)
NAMES = {x.lower(): x for x in TOPICS}


def concepts(text):
    return list(dict.fromkeys(NAMES[m.group().lower()] for m in PATTERN.finditer(text)))


def label(text, default):
    return next(iter(concepts(text)), default)


def graph(c, docs, course, term):
    """Separate teaching relations from co-occurrence. Only live shared pages supply edges."""
    sources = defaultdict(list)
    pairs = {}
    counts = defaultdict(int)
    linked = defaultdict(dict)
    relations = []
    curated = {}
    from .lessons import LESSONS, SOURCE

    for d in sorted(docs, key=lambda d: (d["course"] != course, d["source"] == SOURCE)):
        if d["owner"] or d["term"] > term or d["kind"] == "作业":
            continue
        main = d["course"] == course
        if not main and not counts:
            break
        for p in c.execute(
            "SELECT p.id,p.loc,substr(p.body,1,1500) body,r.summary FROM pages p LEFT JOIN review_cards r ON r.page=p.id WHERE p.doc=? ORDER BY p.id",
            (d["id"],),
        ):
            card = (
                next(
                    (
                        x
                        for x in LESSONS.get(d["course"], [])
                        if x["fact"] == p["summary"]
                    ),
                    None,
                )
                if d["source"] == SOURCE
                else None
            )
            words = (
                concepts(p["body"])[:10]
                if not card
                else list(
                    dict.fromkeys(y for a, _, b in card["triples"] for y in (a, b))
                )
            )
            if not words:
                continue
            ref = dict(
                doc=d["id"],
                page=p["id"],
                loc=p["loc"],
                title=d["title"],
                course=d["name"],
                ver=d["ver"],
                example=bool(card),
            )
            if main:
                if card:
                    for a, relation, b in card["triples"]:
                        relations.append(
                            dict(
                                a=a,
                                b=b,
                                relation=relation,
                                ref=ref,
                                detail=card["fact"],
                            )
                        )
                        curated[a] = curated[b] = True
                for word in words:
                    counts[word] += 1
                    if len(sources[word]) < 3:
                        sources[word].append(ref)
                if not card:
                    for x, y in combinations(sorted(words), 2):
                        pair = pairs.setdefault((x, y), dict(count=0, ref=ref))
                        pair["count"] += 1
            else:
                for word in words:
                    if word in counts:
                        linked[word].setdefault(d["course"], ref)
    names = (
        list(curated)
        + sorted((w for w in counts if w not in curated), key=lambda w: -counts[w])[:48]
    )
    from .syllabus import course_map

    return {
        "syllabus": course_map(c, docs) if course == "se" else None,
        "nodes": [
            dict(
                name=n,
                count=counts[n],
                sources=sources[n],
                related=list(linked[n].values())[:4],
            )
            for n in names
        ],
        "relations": [] if course == "se" else relations,
        "edges": [
            dict(a=a, b=b, **v)
            for (a, b), v in pairs.items()
            if a in names and b in names
        ],
    }
