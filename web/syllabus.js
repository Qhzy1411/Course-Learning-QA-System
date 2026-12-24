// Course outline, directed relationships and slide links have separate semantics.
const seCount = (c) => c.groups.reduce((sum, g) => sum + g.points.length, 0);
const seLabel = (name) => (name === "分支覆盖" ? "分支覆盖（判定覆盖）" : name);
function seOpen(ref, label, cls = "link") {
  return ref
    ? button(
        "read",
        label + `<small>${esc(ref.loc)}</small>`,
        ref.doc + ":" + ref.page,
        cls,
      )
    : "";
}
function seOverview(chapters) {
  const samples = [
    "软件危机 · 工程目标 · 职业道德",
    "过程模型 · 敏捷开发 · DevOps",
    "需求工程 · 用例 · 智能体辅助分析",
    "内聚与耦合 · 设计原则 · 重构",
    "配置管理 · Git · 缺陷追踪",
    "黑盒测试 · 白盒测试 · 测试层次",
    "代码质量 · 防御式编程 · TDD",
    "4+1 视图 · 微服务 · 云原生",
  ];
  return `<div class="se-map">
 <svg viewBox="0 0 1000 400" preserveAspectRatio="none" aria-hidden="true">${chapters
   .map((c, i) => {
     const x = i < 4 ? 320 : 680,
       y = 50 + (i % 4) * 100;
     return `<path d="M500 200 C${x} 200  ${i < 4 ? 480 : 520} ${y} ${x} ${y}" fill="none" stroke="${graphColors[i % 4]}" stroke-opacity=".52" stroke-width="2"/>`;
   })
   .join("")}</svg>
 <div class="se-core"><strong>软件工程</strong><span>8 章 · ${chapters.reduce((a, c) => a + seCount(c), 0)} 个知识点</span></div>
 ${chapters.map((c, i) => `<button class="se-ch tone${i % 4}" data-se="${c.number}"><span class="se-num">0${c.number}</span><span><b>${esc(c.name)}</b><small>${samples[i]}</small></span><span class="se-size">${seCount(c)} ›</span></button>`).join("")}</div>`;
}
function seCoverage(map) {
  const pos = {
    条件组合覆盖: [102, 24],
    "分支-条件覆盖": [102, 105],
    条件覆盖: [102, 186],
    分支覆盖: [310, 186],
    路径覆盖: [310, 105],
    语句覆盖: [310, 267],
  };
  return `<section class="se-coverage">
 <div><h3>白盒测试 · 覆盖准则之间的关系</h3><p>沿箭头阅读。满足较强的准则时，也满足箭头指向的准则。</p><p>例如，路径覆盖能保证分支覆盖，分支覆盖能保证语句覆盖。条件覆盖和分支覆盖互不保证。</p>${seOpen(map.coverageRef, "查看课件")}</div>
 <svg role="img" aria-label="${map.coverage.map(([a, b]) => a + "保证" + b).join("，")}" viewBox="0 0 412 291"><defs><marker id="se-arrow" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto"><path d="M0 0L6 3L0 6Z" fill="#45817e"/></marker></defs>
 ${map.coverage
   .map(([a, b]) => {
     const [x, y] = pos[a],
       [nx, ny] = pos[b];
     const line =
       x === nx
         ? `M${x} ${y + 20} V${ny - 22}`
         : `M${x + 52} ${y + 20} L${nx - 52} ${ny - 22}`;
     return `<path d="${line}" stroke="#45817e" fill="none" stroke-width="2" marker-end="url(#se-arrow)"/>`;
   })
   .join("")}
 ${Object.entries(pos)
   .map(
     ([word, [x, y]]) =>
       `<rect x="${x - 85}" y="${y - 20}" rx="14" width="170" height="40" fill="#edfaf8" stroke="#77bdb6"/><text x="${x}" y="${y + 6}" fill="#095c59" font-size="17" font-weight="600" text-anchor="middle">${word}</text>`,
   )
   .join("")}</svg></section>`;
}
function seBranch(g, i) {
  return `<section id="se-g${i}" class="se-branch tone${i % 4}"><div class="se-head"><h3>${esc(g.name)}</h3>${seOpen(g.ref, "")}</div>
 ${g.description ? `<p>${esc(g.description)}</p>` : ""}
 <div class="se-leaves">${g.points
   .map((p, j) => {
     const text = esc(seLabel(p.name));
     return `<div id="se-p${i}-${j}">${p.ref ? seOpen(p.ref, `<span>${text}</span>`, "se-point") : `<span class="se-point">${text}</span>`}</div>`;
   })
   .join("")}</div></section>`;
}
function seChapter(map, ch) {
  const testing = ch.number === 6;
  return `<div class="se-tree">${testing ? '<div class="se-root">测试用例设计方法</div>' : ""}<div class="se-pair">${ch.groups.map((g, i) => (testing && i === 2 ? `</div>${seCoverage(map)}<div class="se-root">测试层次、过程与实践</div><div class="se-pair">` : "") + seBranch(g, i)).join("")}</div></div>`;
}
function seTopics(map) {
  return map.chapters.flatMap((c) =>
    c.groups.flatMap((g, i) => [
      { c, g, id: "se-g" + i, name: g.name },
      ...g.points.map((p, j) => ({
        c,
        g,
        id: "se-p" + i + "-" + j,
        name: seLabel(p.name),
      })),
    ]),
  );
}
function seLinks(map, ch) {
  const items = seTopics(map);
  const endpoint = (p) =>
    `<button data-se="${p.c.number}" data-target="${p.id}"><small>第 ${p.c.number} 章</small>${esc(p.name)}</button>`;
  const lines = map.links
    .map(([a, rel, b]) => {
      const left = items.find((t) => t.name === a),
        right = items.find((t) => t.name === b && t.c !== left?.c);
      if (!left || !right || (ch && left.c !== ch && right.c !== ch)) return "";
      return `<div>${endpoint(left)}<span>${esc(rel)} →</span>${endpoint(right)}</div>`;
    })
    .join("");
  return lines
    ? `<section class="se-links"><h3>跨章联系</h3>${lines}</section>`
    : "";
}
function syllabusView(data, num = 0) {
  const map = data.syllabus,
    ch = map.chapters.find((c) => c.number === num);
  const points = map.chapters.flatMap((c) => c.groups.flatMap((g) => g.points));
  const refs = points.filter((p) => p.ref).length;
  const near = data.edges[0]?.a;
  return `<section class="card se-card"><div class="spread wrap se-bar"><div class="row wrap">${ch ? `<button class="link" data-se="0">‹ 课程总览</button><h2>第 ${num} 章　${esc(ch.name)}</h2>` : "<h2>知识图谱</h2>"}<small>${ch ? seCount(ch) + " 个知识点" : "选择章节展开知识点"}</small></div>
 <input type="search" id="se-search" aria-label="查找知识点" placeholder="查找知识点，如判定覆盖"></div>
 <div id="se-results" hidden></div>
 <div id="se-main">${ch ? seChapter(map, ch) : seOverview(map.chapters)}
 <div class="spread wrap se-foot"><small>${refs === points.length ? "点击带页码的知识点，打开对应课件原页。" : "当前资料库可定位 " + refs + " / " + points.length + " 个知识点，未带页码的条目仅展示课程提纲。"}</small>${near ? button("explore", "探索同页关联", near, "link") : ""}</div>
 ${seLinks(map, ch)}</div></section>`;
}
document.addEventListener("input", (e) => {
  if (e.target.id !== "se-search") return;
  const key = e.target.value.trim().toLowerCase(),
    list = $("#se-results");
  $("#se-main").hidden = !!key;
  list.hidden = !key;
  if (!key) return;
  const hits = seTopics(conceptData.syllabus).filter((t) =>
    t.name.toLowerCase().includes(key),
  );
  list.innerHTML =
    hits
      .map(
        (t) =>
          `<button data-se="${t.c.number}" data-target="${t.id}"><b>${esc(t.name)}</b><small>第 ${t.c.number} 章 · ${esc(t.c.name)} / ${esc(t.g.name)}</small></button>`,
      )
      .join("") || "<p>没有匹配的知识点，请尝试更短的关键词。</p>";
});
document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-se]");
  if (!el) return;
  $("#page").innerHTML = syllabusView(conceptData, Number(el.dataset.se));
  const hit = document.getElementById(el.dataset.target);
  if (hit) {
    hit.classList.add("se-hit");
    hit.scrollIntoView({ block: "center" });
    hit.querySelector("button")?.focus({ preventScroll: true });
  } else $("#page").scrollIntoView({ block: "start" });
});
