// Explain the method using evidence the student can inspect.
function explanation(t) {
  if (t.state !== "answered" || t.stale) return "";
  const refs = new Map();
  for (const line of t.answer.split(/\n|(?<=。)(?=[^\[])/)) {
    for (const m of line.matchAll(/\[(\d+)\]/g)) {
      const id = Number(m[1]);
      if (t.refs[id - 1])
        refs.set(id, (refs.get(id) || "") + line.replace(/\[\d+\]/g, ""));
    }
  }
  if (!refs.size) return "";
  const joint =
    new Set([...refs.keys()].map((i) => t.refs[i - 1].course)).size > 1;
  const method = joint
    ? "先找两门课共同讨论的概念，再分别核对它们作用于什么对象。名称相同，能否据此断定实现也相同？"
    : /区别|对比|比较|异同/.test(t.question)
      ? "选定同一个比较条件，分别从原文找出两者的规则，再用同一个例子验证差异。"
      : /为什么|原因|为何/.test(t.question)
        ? "区分已知条件与结果，找出原文中连接两者的说明。改变其中一个条件，再检查结论是否成立。"
        : /包括|包含|哪些/.test(t.question)
          ? "对照原文逐项核对分类和范围，留意列举的是完整清单还是部分示例。"
          : "在原文中找出定义和适用条件，试举一个满足条件的例子，再改变一个条件检验结论。";
  const steps = [...refs]
    .map(([i, claim]) => {
      const ref = t.refs[i - 1],
        text = ref.text.slice(0, 420).trim();
      const fragments = [...text.matchAll(/[^。\n；]+/g)];
      const score = (x) =>
        new Set(
          Array.from(x, (_, j) => x.slice(j, j + 2)).filter(
            (w) => w.length === 2 && claim.includes(w),
          ),
        ).size;
      const best = fragments.sort((a, b) => score(b[0]) - score(a[0]))[0];
      let start = Math.max(0, (best?.index || 0) - 55);
      if (text.length < 240) start = 0;
      const snippet =
        (start ? "…" : "") +
        text.slice(start, start + 240) +
        (text.length > start + 240 ? "…" : "");
      return `<div class="evidence-line"><small>[${i}] ${ref.course === t.course ? "本课原文" : "跨课对照"} · ${esc(ref.name)} · v${ref.ver}</small><p>${markup(snippet)}</p>${button("source", "核对 " + esc(ref.title) + " · " + esc(ref.loc), ref.id + ":" + ref.page, "link")}</div>`;
    })
    .join("");
  return `<details class="evidence"><summary>解题说明与依据</summary><div class="stack"><p>${method}</p>${steps}</div></details>`;
}

function reviewBlock(data, compact = false) {
  const open = data.mistakes.filter((x) => x.state === "需巩固"),
    solved = data.mistakes.filter((x) => x.state === "已订正");
  if (compact && !data.mistakes.length) return "";
  const row = (
    x,
  ) => `<article class="item stack"><div class="spread wrap"><div class="row wrap"><span class="pill ${x.state === "需巩固" ? "amber" : "green"}">${x.misses > 1 && x.state === "需巩固" ? "重复出错" : x.state}</span><b>${esc(x.topic)}</b></div><small>${x.demo ? "模拟记录 · " : ""}${x.kind} · ${x.objective ? "客观题" : "自评"} · ${x.tries} 次作答</small></div>
 <p>${esc(x.title)}</p><small>${esc(x.source)} · ${x.misses} 次需巩固</small>
 <div class="row wrap">${x.task ? button("retry-quiz", "再练这道题", x.task + ":" + x.idx, "outline") : button("read", "重新作答", x.doc + ":" + x.page, "outline")}${x.task ? button("read", "查看原文", x.doc + ":" + x.page, "link") : ""}</div>
 <details><summary>查看${x.task ? "原文提示" : "解析"}</summary><p>${esc(x.hint)}</p></details></article>`;
  return `<section class="card review-card"><div class="spread wrap"><h2>错题巩固</h2><small>${open.length} 题需巩固　${solved.length} 题已订正</small></div>
 ${
   open.length
     ? `<div class="tipline"><div><strong>先复习「${esc(open[0].topic)}」</strong><p>先独立重做，再用原文检查容易遗漏的条件。</p></div>${button("coach", "AI 复习建议", "", "outline")}</div><div id="coach-result" aria-live="polite"></div>${open
         .slice(0, compact ? 3 : open.length)
         .map(row)
         .join("")}`
     : '<p class="muted">当前没有需要巩固的题目。</p>'
 }
 ${solved.length ? `<details><summary>已订正 · ${solved.length} 题</summary>${solved.map(row).join("")}</details>` : ""}
 ${compact ? button("tab", "查看学习分析 →", "学习分析", "link") : ""}</section>`;
}
function personalView(data) {
  const metrics = [
    [data.asks, "有效提问"],
    [data.work, "作业与练习题"],
    [data.practiced - data.work, "自测题"],
    [data.mistakes.filter((x) => x.state === "已订正").length, "已订正"],
  ];
  return `<div class="stack"><section class="panel stack"><div class="spread wrap"><h2>我的学习回顾</h2><small>${data.demo ? "含模拟记录 · " : ""}仅自己可见</small></div><div class="metrics">${metrics.map(([n, label]) => `<div><b>${n}</b><small>${label}</small></div>`).join("")}</div>
 <small>问答与自测取最近 100 条课程记录，作业按当前版本统计。相同题目多次作答只计 1 题，跳过不计。</small>
 ${data.tags.length ? `<div class="row wrap">${data.tags.map((x) => `<span class="pill">${esc(x)}</span>`).join("")}</div>` : ""}</section>
 ${
   data.topics.length
     ? `<section class="card"><h2>按知识点回顾</h2><small>优先列出需巩固题数较多的 5 个主题，未识别出知识点时按资料名称归类。</small>${data.topics
         .slice(0, 5)
         .map(
           (x) =>
             `<div class="item spread wrap"><div><strong>${esc(x.name)}</strong><br><small>提问 ${x.asked} 次　练习 ${x.done} 题　需巩固 ${x.open} 题　已订正 ${x.fixed} 题</small>${x.retried ? `<br><small>答错后重练的 ${x.retried} 道客观题中，${x.next_correct} 道在首次重练时答对。</small>` : ""}</div>${button("topic-search", "查相关原文", x.name, "link")}</div>`,
         )
         .join("")}</section>`
     : ""
 }
 ${reviewBlock(data)}
 ${data.repeated.length ? `<section class="card"><h2>反复提问</h2>${data.repeated.map((x) => `<div class="item spread wrap">${button("task", esc(x.title), x.task, "link")}<small>提问 ${x.count} 次</small></div>`).join("")}</section>` : ""}
 <section class="card"><h2>最近的学习过程</h2>${data.timeline.map((x) => `<div class="item path-event"><span class="pill">${esc(x.action)}</span><div>${esc(x.title)}<br><small>${timing(x.time)}</small></div></div>`).join("") || '<p class="muted">提问或完成一次练习后，这里会按时间显示学习记录。</p>'}</section>
 ${
   data.can_share || data.enabled
     ? `<section class="card stack"><div class="spread wrap"><h3>参与本课汇总统计</h3>${button("participate", data.enabled ? "退出统计" : "自愿加入", data.enabled ? "off" : "on", "outline")}</div>
 <small>默认关闭。加入后仅统计此后共享作业与练习的客观题结果。至少 5 人出现同一错误才向课程管理员显示汇总。退出会移除本人的统计贡献。</small></section>`
     : ""
 }</div>`;
}
let classData;
function classView(data, live = false) {
  classData = data;
  const demo = data.example?.people > 0,
    sample = demo && !live;
  const items = sample ? data.example.items : data.items;
  const total = items.reduce((sum, x) => sum + x.missed, 0);
  const bars = items
    .map((x, i) => {
      const rate = sample
        ? Math.round((100 * x.missed) / data.example.people)
        : null;
      return `<div class="rank-line"><span>${i + 1}</span><strong>${esc(x.topic)}</strong>
      <progress aria-label="${esc(x.topic)}首次答错人数" max="${sample ? data.example.people : items[0].missed}" value="${x.missed}"></progress><b>${x.missed} 人${sample ? " · " + rate + "%" : ""}</b></div>`;
    })
    .join("");
  const card = (
    x,
  ) => `<article class="card stack teaching-card"><div class="spread wrap"><h3>${esc(x.topic)}</h3><span class="pill amber">首次答错 ${x.missed} 人</span></div>
    <p>${esc(x.stem.replace(x.topic + " · ", ""))}</p>
    <div class="paths">${Object.entries(x.paths)
      .map(
        ([k, n]) =>
          `<div><small>${esc(k.split(" → ").pop())}</small><strong>${n} <small>人</small></strong></div>`,
      )
      .join("")}</div>
    <div class="kg-lesson"><b>讲评要点</b><p>${markup(x.explanation)}</p></div>
    <div>${button("read", esc(x.title + " · " + x.loc) + " " + icon("arrow"), x.doc + ":" + x.page, "link")}</div></article>`;
  return `<div class="stack"><section class="card stack">
    <div class="spread wrap"><h2>班级易错点</h2>${demo ? `<div class="filters">${button("class-mode", "演示班级", "demo", sample ? "active" : "")}${button("class-mode", "实际参与", "live", sample ? "" : "active")}</div>` : ""}</div>
    ${
      sample
        ? `<div class="demo-hint">模拟数据 · ${data.example.people} 名学生，每人完成相同的 ${items.length} 道题</div>
     <div class="metrics"><div><b>${data.example.attempts}</b><small>累计作答</small></div><div><b>${total}</b><small>首次答错人次</small></div><div><b>${items.reduce((s, x) => s + (x.paths["首次答错 → 重练正确"] || 0), 0)}</b><small>重练答对人次</small></div><div><b>${items.length}</b><small>易错题</small></div></div>`
        : `<small>只统计自愿加入后完成的共享客观题。单题及每条路径分别达到 ${data.threshold} 人后显示。</small>`
    }
    ${items.length ? `<div class="class-bars"><h3>首次答错人数</h3>${bars}</div>` : ""}</section>
    ${items.map(card).join("") || empty("暂无达到展示人数的易错题", "可在知识图谱中查看课程概念及其对应的讲授材料。")}</div>`;
}
function homeReview(data) {
  if (!data.asks && !data.practiced) return "";
  const open = data.mistakes.filter((x) => x.state === "需巩固");
  return `<div class="card home-review"><div class="spread wrap"><h3>继续学习</h3><small>${data.demo ? "含模拟记录 · " : ""}仅自己可见</small></div>
  <div class="resume-grid">${[
    ["历史问答", data.asks + " 次提问", "回看问答"],
    [
      "学习分析",
      open.length + " 题需巩固",
      open.length ? open[0].topic : "查看学习分析",
    ],
    [
      "期末讲义",
      data.mistakes.length - open.length + " 题已订正",
      "回顾复习要点",
    ],
  ]
    .map(([tab, line, caption]) =>
      button(
        "tab",
        `<span><b>${line}</b><small>${esc(caption)}</small></span>${icon("arrow")}`,
        tab,
      ),
    )
    .join("")}</div></div>`;
}
let conceptData;
const compactGraph = matchMedia("(max-width: 680px)");
const graphColors = ["#2356cb", "#087d76", "#7750be", "#bb6123"];
function graphView(data, selected, explore = false) {
  conceptData = data;
  if (data.syllabus && !explore) return syllabusView(data);
  if (!data.nodes.length)
    return empty(
      "还没有可连接的知识点",
      "图谱从当前可访问的共享教材、课件和练习中提取概念。",
    );
  const node = data.nodes.find((n) => n.name === selected) || data.nodes[0],
    active = node.name;
  const rel = data.relations || [],
    deck = new Set(rel.flatMap((e) => [e.a, e.b]));
  const hasMap = deck.size > 0 && !explore && deck.has(active);
  const near = data.edges
    .filter((e) => e.a === active || e.b === active)
    .sort((a, b) => b.count - a.count);
  const narrow = compactGraph.matches,
    w = narrow ? 420 : 960,
    h = narrow ? 628 : 510;
  const place = new Map(),
    edges = [];
  function put(name, x, y, r, tone, level) {
    place.set(name, { name, x, y, r, tone, level });
  }
  if (hasMap) {
    const root = rel[0].a;
    put(root, ...(narrow ? [210, 302, 46] : [480, 217, 61]), 0, 0);
    const slots = narrow
      ? [
          [
            [101, 164],
            [53, 47],
            [48, 315],
          ],
          [
            [319, 164],
            [367, 47],
            [372, 315],
          ],
          [
            [210, 468],
            [61, 562],
            [359, 562],
          ],
        ]
      : [
          [
            [255, 150],
            [78, 66],
            [78, 292],
          ],
          [
            [705, 150],
            [882, 66],
            [882, 292],
          ],
          [
            [480, 430],
            [235, 438],
            [725, 438],
          ],
        ];
    rel
      .filter((e) => e.a === root)
      .forEach((e, i) => {
        const [mid, ...ends] = slots[i];
        put(e.b, ...mid, narrow ? 39 : 52, i + 1, 1);
        edges.push(e);
        rel
          .filter((t) => t.a === e.b)
          .forEach((t, j) => {
            put(t.b, ...ends[j], narrow ? 35 : 44, i + 1, 2);
            edges.push(t);
          });
      });
  } else {
    const nodes = near
      .slice(0, narrow ? 6 : 8)
      .map((e) => (e.a === active ? e.b : e.a));
    put(active, w / 2, h / 2, narrow ? 46 : 57, 0, 0);
    nodes.forEach((s, i) => {
      const a = (Math.PI * 2 * i) / nodes.length - Math.PI / 2;
      put(
        s,
        w / 2 + (narrow ? 148 : 346) * Math.cos(a),
        h / 2 + (narrow ? 241 : 190) * Math.sin(a),
        narrow ? 36 : 42,
        (i % 3) + 1,
        1,
      );
    });
    edges.push(...near.filter((e) => place.has(e.a) && place.has(e.b)));
  }
  const extras = data.edges
    .filter(
      (e) =>
        place.has(e.a) &&
        place.has(e.b) &&
        !edges.some(
          (v) => [v.a, v.b].includes(e.a) && [v.a, v.b].includes(e.b),
        ),
    )
    .sort((a, b) => b.count - a.count)
    .filter((e) => {
      const a = place.get(e.a),
        b = place.get(e.b);
      if (a.tone === b.tone || !a.level || !b.level) return false;
      const dx = b.x - a.x,
        dy = b.y - a.y;
      return ![...place.values()].some((p) => {
        if (p === a || p === b) return false;
        const t = Math.max(
          0,
          Math.min(
            1,
            ((p.x - a.x) * dx + (p.y - a.y) * dy) / (dx * dx + dy * dy),
          ),
        );
        return Math.hypot(a.x + t * dx - p.x, a.y + t * dy - p.y) < p.r + 18;
      });
    })
    .slice(0, narrow ? 2 : 4);
  const link = (e, extra = false) => {
    const a = place.get(e.a),
      b = place.get(e.b),
      dx = b.x - a.x,
      dy = b.y - a.y;
    const len = Math.hypot(dx, dy),
      ux = dx / len,
      uy = dy / len;
    const x = a.x + ux * (a.r + 4),
      y = a.y + uy * (a.r + 4),
      xx = b.x - ux * (b.r + 7),
      yy = b.y - uy * (b.r + 7);
    const color = extra ? "#a8b6ca" : graphColors[b.tone || a.tone];
    const label = e.relation || e.count + " 页",
      size = narrow ? 14 : 16;
    const act = e.a === active || e.b === active;
    return `<g opacity="${extra ? 0.78 : act || active === rel[0]?.a ? 1 : 0.74}">
      <line x1="${x}" y1="${y}" x2="${xx}" y2="${yy}" stroke="${color}" stroke-width="${act ? 2.6 : 1.9}" ${extra ? 'stroke-dasharray="5 6"' : e.relation ? `marker-end="url(#pointer${b.tone})"` : ""}/>
      ${extra ? "" : `<g transform="translate(${(x + xx) / 2} ${(y + yy) / 2})"><rect x="${(-label.length * size) / 2 - 6}" y="-12" width="${label.length * size + 12}" height="24" rx="6" fill="#fafcff"/><text y="5" fill="#465974" font-size="${size}" text-anchor="middle">${esc(label)}</text></g>`}</g>`;
  };
  const glyph = (p) => {
    const name = p.name,
      isActive = name === active,
      tone = graphColors[p.tone];
    const small = p.level === 2,
      width = narrow ? 4 : 5;
    let lines = [name];
    if (name.length > width && /[一-龥]/.test(name)) {
      const split = Math.ceil(name.length / 2);
      lines = [name.slice(0, split), name.slice(split)];
    }
    const size = Math.min(
      narrow ? (small ? 15 : 17) : small ? 17 : p.level ? 19 : 22,
      Math.floor((p.r * 1.87) / Math.max(...lines.map((l) => l.length))),
    );
    return `<g class="kg-node" data-topic="${esc(name)}" transform="translate(${p.x} ${p.y})" tabindex="0" role="button" aria-label="${esc(name)}" aria-pressed="${isActive}">
       <circle r="${p.r + 6}" fill="${tone}" fill-opacity="${isActive ? 0.15 : 0.045}" stroke="${tone}" stroke-opacity="${isActive ? 0.53 : 0}" />
       <circle r="${p.r}" fill="${small ? "#fff" : tone}" stroke="${tone}" stroke-width="2" />
       <text font-size="${size}" font-weight="600" text-anchor="middle" fill="${small ? tone : "#fff"}">${lines.map((l, i) => `<tspan x="0" y="${size * (0.35 + (i - (lines.length - 1) / 2) * 1.18)}">${esc(l)}</tspan>`).join("")}</text></g>`;
  };
  const source = (r, label) =>
    button(
      "read",
      esc(label || r.course + " · " + r.title + " · " + r.loc) +
        " " +
        icon("arrow"),
      r.doc + ":" + r.page,
      "link kg-ref",
    );
  const linked = rel.filter((e) => e.a === active || e.b === active);
  const samples = [...new Map(linked.map((e) => [e.ref.page, e])).values()];
  const pageList = node.sources.filter((r) => !r.example);
  const graph =
    place.size > 1
      ? `<div class="map-board" data-explore="${!hasMap}">
      <svg class="network" role="group" aria-label="知识点及关系，选择节点查看解释" viewBox="0 0 ${w} ${h}" xmlns="http://www.w3.org/2000/svg">
      <defs>${graphColors.map((c, i) => `<marker id="pointer${i}" markerWidth="9" markerHeight="9" refX="8" refY="4.5" orient="auto" markerUnits="userSpaceOnUse"><path d="M0 0 L9 4.5 L0 9 Z" fill="${c}"/></marker>`).join("")}</defs>
      ${extras.map((e) => link(e, true)).join("")}${edges.map((e) => link(e)).join("")}${[...place.values()].map(glyph).join("")}</svg>
      <div class="kg-legend"><span>${hasMap ? "→　概念关系" : "—　共同出现的页数"}</span>${extras.length ? "<span>┄　同页出现</span>" : ""}<span>选择节点查看讲解与出处</span></div>
    </div>`
      : empty("本页未找到同页概念", "可直接查看下方资料，或切换其他知识点。");
  return `<div class="stack"><section class="card graph-card">
    <div class="spread wrap"><h2>知识图谱</h2><div class="row wrap">
    ${data.syllabus ? '<button class="link" data-se="0">课程总览</button>' : ""}${deck.size ? button("concept", "主题全图", rel[0].a, hasMap ? "link" : "outline") : ""}
    ${near.length ? button("explore", "同页关联", active, !hasMap ? "link" : "outline") : ""}
    <select aria-label="选择知识点" id="concept-select">${data.nodes.map((n) => `<option ${n === node ? "selected" : ""}>${esc(n.name)}</option>`).join("")}</select></div></div>
    ${graph}
    <div class="kg-info stack">
    <div class="spread wrap"><h2 class="focus-topic">${esc(active)}</h2>${!admin ? button("topic-search", "检索相关原文", active, "outline") : ""}</div>
    ${samples.map((e) => `<div class="kg-lesson"><p>${esc(e.detail)}</p>${source(e.ref, "概念练习 · " + e.ref.loc)}</div>`).join("")}
    ${pageList.length ? `<div class="kg-links"><b>本课出处</b>${pageList.map((r) => source(r, r.title + " v" + r.ver + " · " + r.loc)).join("")}</div>` : ""}
    ${node.related.length ? `<div class="kg-links"><b>跨课对照</b>${node.related.map((r) => source(r)).join("")}</div>` : ""}
    ${near.length ? `<details><summary>同页关联与出处 · ${near.length} 项</summary>${near.map((e) => `<div class="spread wrap item">${button("concept", esc(e.a === active ? e.b : e.a) + " · " + e.count + " 页", e.a === active ? e.b : e.a, "link")}${source(e.ref)}</div>`).join("")}</details>` : ""}
    </div></section></div>`;
}
function pickConcept(el) {
  const name = el.dataset.topic;
  $("#page").innerHTML = graphView(
    conceptData,
    name,
    el.closest(".map-board").dataset.explore === "true",
  );
  const next = [...document.querySelectorAll(".kg-node")].find(
    (n) => n.dataset.topic === name,
  );
  next?.focus({ preventScroll: true });
}
document.addEventListener("click", (e) => {
  const el = e.target.closest(".kg-node");
  if (el) pickConcept(el);
});
document.addEventListener("keydown", (e) => {
  const el = e.target.closest(".kg-node");
  if (el && ["Enter", " "].includes(e.key)) {
    e.preventDefault();
    pickConcept(el);
  }
});
compactGraph.addEventListener("change", () => {
  const select = $("#concept-select");
  if (select)
    $("#page").innerHTML = graphView(
      conceptData,
      select.value,
      !!conceptData.syllabus,
    );
});
