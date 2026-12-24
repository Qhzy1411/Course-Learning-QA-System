"use strict";
const $ = (s) => document.querySelector(s),
  app = $("#app"),
  dialog = $("#dialog");
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
// Escape untrusted content before adding a small set of inert inline tags.
function markup(text, plain = false) {
  return esc(text)
    .replace(/^ {0,3}#{1,6}[ \t]+(?=\S)/gm, "")
    .replace(/^ {0,3}[-*+][ \t]+(?=[\u3400-\u9fff])/gm, "• ")
    .replace(
      /\x60([^\x60\n]+)\x60|(?<![\w*])\*\*(?![\s*])([^*\n]*?[^\s*\n])\*\*(?![\w*])/g,
      (_, code, bold) => {
        if (plain) return code ?? bold;
        return code !== undefined
          ? "<code>" + code + "</code>"
          : "<strong>" + bold + "</strong>";
      },
    );
}
const icons = {
  course: "M4 5h6l2 2h9v13H3V5zM3 10h18",
  cloud: "M7 19a5 5 0 1 1 0-10 6 6 0 0 1 12 2 4 4 0 1 1 0 8z",
  code: "M8 6l-6 6 6 6m8 0 6-6-6-6M14 3l-4 18",
  image: "M3 4h18v16H3zM3 17l6-6 4 4 3-3 5 5M15 8h.1",
  graph:
    "M9 6a3 3 0 1 0 6 0 3 3 0 1 0-6 0M2 18a3 3 0 1 0 6 0 3 3 0 1 0-6 0m14 0a3 3 0 1 0-6 0 3 3 0 1 0 6 0M10 9l-4 6m8-6 4 6M8 18h8",
  slides: "M3 3h18v14H3zM12 17v4M7 21h10M7 12l3-3 3 2 4-4",
  book: "M2 5q6-2 10 1 4-3 10-1v14q-6-2-10 1-4-3-10-1zM12 6v14",
  note: "M3 4h11M3 4v17h17V11M8 16l1-4L19 2l3 3-10 10z",
  quiz: "M4 3h16v18H4zM8 8h8m-8 4h8m-8 4h4",
  spark: "M11 3q0 9 9 9-9 0-9 9 0-9-9-9 9 0 9-9M19 2v5m-2-2h5",
  plus: "M4 12h16M12 4v16",
  close: "M5 5l14 14M19 5L5 19",
  arrow: "M4 12h16m-7-7 7 7-7 7",
  find: "M3 10a7 7 0 1 0 14 0 7 7 0 1 0-14 0m12 5 6 6",
  clock: "M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0M12 7v6l4 2",
};
const icon = (k) =>
  `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[k] || icons.course}"/></svg>`;
const button = (a, text, id = "", cls = "") =>
  `<button type="button" class="${cls}" data-do="${a}" data-id="${esc(id)}">${text}</button>`;
const select = (arr, v) =>
  arr
    .map(
      (x) =>
        `<option value="${esc(x)}" ${x === v ? "selected" : ""}>${markup(x, true)}</option>`,
    )
    .join("");
const brand =
  '<div class="brand"><img alt="" src="/mark.svg">知行<span>课程学习空间</span></div>';
const kinds = ["课件", "电子教材", "作业", "公开习题", "笔记"];
const kindLabel = (x) =>
  ({ 笔记: "我的笔记", 电子教材: "教材电子书", 作业: "课程作业" })[x] || x;
const timing = (n) =>
  new Date(n * 1000).toLocaleString("zh-CN", { hour12: false });
const empty = (a, b = "") => `<div class="card empty"><h3>${a}</h3>${b}</div>`;
let user,
  admin,
  terms = [],
  courses = [],
  docs = [],
  term = 5,
  course,
  tab,
  filter = "",
  task,
  result,
  epoch = 0,
  reading,
  managed = [],
  timer;
const currentDocs = () => docs.filter((d) => d.course === course.id);
const titleState = {
  ready: "待发布",
  live: "已发布",
  failed: "处理失败",
  stopped: "已停用",
  withdrawn: "已撤回",
  processing: "处理中",
  pending: "待处理",
};
const stateText = {
  answered: "依据课程资料整理",
  missing: "当前资料依据不足，请补充关键词或向任课教师核实。",
  found: "已找到相关原文",
  timeout: "回答生成超时，可以先阅读下方原文。",
  changed: "课程资料已更新，请重新检索。",
  withdrawn: "相关资料已撤回，回答及引用已隐藏。",
  running: "正在整理回答，请稍后刷新。",
  uncertain: "回答依据无法核实，请直接检查以下原文。",
  unavailable: "本地模型暂不可用，请先查阅原文或稍后重试。",
  conflict: "不同资料的要求可能有分歧，请对照任务和适用范围，向任课教师核实。",
};
function toast(s) {
  clearTimeout(timer);
  $("#toast").textContent = s;
  $("#toast").hidden = false;
  timer = setTimeout(() => ($("#toast").hidden = true), 3900);
}
function error(e) {
  if (dialog.open && $("#err")) $("#err").textContent = e.message;
  else toast(e.message);
}
async function api(path, data) {
  const actor = user;
  const headers = actor ? { "X-Active-Account": actor } : {};
  const r = await fetch(
    "/api/" + path,
    data === undefined
      ? { headers }
      : {
          method: "POST",
          headers: { ...headers, "Content-Type": "application/json" },
          body: JSON.stringify(data),
        },
  );
  const v = await r.json();
  if (actor !== user) throw Error("账号已切换，请重新操作。");
  if (!r.ok) {
    if (r.status === 401 && path !== "login") {
      login();
      throw Error("请重新登录");
    }
    throw Error(v.error || "请求失败");
  }
  return v;
}
function modal(title, content, wide = false) {
  dialog.className = wide ? "wide" : "";
  dialog.innerHTML = `<div class="bar spread"><h2>${esc(title)}</h2>${button("close", icon("close") + "关闭")}</div><div class="content"><p class="error" id="err"></p>${content}</div>`;
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}
let protectedMode = false;
function login(account = "student") {
  epoch++;
  user = null;
  task = result = reading = null;
  docs = [];
  terms = courses = [];
  course = null;
  managed = [];
  dialog.close();
  dialog.innerHTML = "";
  app.innerHTML = `<div class="login card"><section>${brand}<img src="/art.svg" class="ill" alt=""><div><h1>让学过的知识连起来</h1><p>跨课程查原文，随问随练，积累自己的复习讲义。</p></div></section>
 <form class="stack" id="login"><h2>登录学习空间</h2><small>选择演示身份</small>
 <div class="filters">${[
   ["student", "学生 A"],
   ["peer", "学生 B"],
   ["admin", "管理员"],
 ]
   .map(([v, t]) => button("account", t, v, v === account ? "active" : ""))
   .join("")}</div>
 <small>${account === "admin" ? "发布课程资料，处理引用反馈。" : "两位学生共享课程资料，各自保存笔记、问答和复习讲义。"}</small>
 <label>账号<input required name="user" autocomplete="username" value="${account}"></label>
 <label>密码<input required name="password" type="password" autocomplete="current-password" placeholder="输入此账号的本机密码"></label>
 ${protectedMode ? '<label>组内课程密钥<input required name="course_key" type="password" autocomplete="off" placeholder="输入启动时使用的课程密钥"></label>' : "<small>公开示例模式 · 组内资料已锁定</small>"}
 <button class="primary">进入${account === "admin" ? "管理" : "学习"}空间 ${icon("arrow")}</button></form></div>`;
}
async function refresh() {
  const data = await api("catalog/courses");
  terms = data.terms;
  courses = data.courses;
  docs = data.docs;
  if (admin) managed = (await api("catalog/manage")).docs;
}
const accountEvents = new BroadcastChannel("atlas-login");
accountEvents.onmessage = () => {
  if (user) login();
};
window.addEventListener("pageshow", (e) => {
  if (e.persisted) location.reload();
});
async function enter(me) {
  user = me.user;
  admin = me.role === "admin";
  term = 5;
  await refresh();
  await choose();
}
async function choose(id) {
  course =
    courses.find((c) => c.id === id) || courses.find((c) => c.term === term);
  task = result = null;
  filter = "";
  await show(admin ? "资料管理" : "学习首页");
}
function termOptions(t) {
  return terms
    .map(
      (name, i) =>
        `<option value="${i + 1}" ${i + 1 === t ? "selected" : ""}>${name}</option>`,
    )
    .reverse()
    .join("");
}
function frame() {
  const list = courses.filter((c) => c.term === term);
  const tabs = admin
    ? ["资料管理", "引用反馈"]
    : ["学习首页", "课程资料", "期末讲义", "历史问答", "引用反馈"];
  app.innerHTML = `<header>${brand}<div class="row"><span class="avatar">${admin ? "管" : "学"}</span><small>${admin ? "课程管理员" : user === "peer" ? "学生 B" : "学生 A"}</small>${button("logout", "退出")}</div></header>
 <div class="layout"><aside><select id="term" aria-label="切换学期">${termOptions(term)}</select><div class="spread"><strong>我的课程</strong><small>${list.length} 门</small></div>
 <div class="nav">${list.map((c) => button("course", `<span class="icon">${icon({ cc: "cloud", se: "code", cv: "image", fa: "graph" }[c.id])}</span><span>${esc(c.name)}<small>${docs.filter((d) => d.course === c.id).length} 份资料</small></span>`, c.id, c.id === course?.id ? "active" : "")).join("")}</div>
 ${admin ? "" : button("add", icon("plus") + "添加课程", "", "add")}</aside>
 <main>${course ? `<div class="spread wrap"><h1>${esc(course.name)}</h1>${button("upload", icon("plus") + (admin ? "上传版本" : "导入资料"), "", "outline")}</div><div class="tabs">${tabs.map((t) => button("tab", t, t, tab === t ? "active" : "")).join("")}</div><div id="page">正在读取…</div>` : empty("这个学期还没有课程", admin ? "切换学期查看已有课程。" : "点击「添加课程」建立自己的学习空间。")}</main></div>`;
}
async function show(t = tab) {
  tab = t;
  const n = ++epoch;
  frame();
  if (!course) return;
  let html = "";
  if (t === "学习首页") html = home();
  if (t === "课程资料") html = library();
  if (t === "资料管理") html = management();
  if (t === "期末讲义") html = guide(await api("study/guide/" + course.id));
  if (t === "历史问答")
    html = historyList((await api("qa/history/" + course.id)).items);
  if (t === "引用反馈") html = feedback((await api("study/feedback")).items);
  if (n !== epoch) return;
  $("#page").innerHTML = html;
  if (
    t === "学习首页" &&
    task?.state === "answered" &&
    !task.stale &&
    !result
  ) {
    try {
      const quiz = await api("study/quiz/" + task.id);
      if (n === epoch) $("#practice").innerHTML = quizForm(quiz);
    } catch (e) {
      if (n === epoch) $("#practice").textContent = e.message;
    }
  }
}
const examples = {
  cc: ["容器编排和操作系统的资源调度有什么联系？", "什么是虚拟化？"],
  se: ["什么是边界值分析？", "需求分析包括哪些内容？"],
  ds: ["队列有什么特点？", "栈与队列有什么区别？"],
  os: ["调度算法的作用是什么？"],
};
function home() {
  const list = currentDocs();
  const examplesHere =
    examples[course.id] ||
    list
      .filter((d) => ["课件", "公开习题"].includes(d.kind))
      .slice(0, 2)
      .map((d) => d.title);
  return `<div class="panel"><img class="art" src="/art.svg" alt=""><div class="hero"><h2>今天想弄懂什么？</h2><p class="muted">先查本课资料，必要时自动关联本学期和以往课程。</p></div>
 <form id="ask" class="ask"><textarea aria-label="问题" name="q" rows="2" required maxlength="1000" placeholder="输入知识点或问题…"></textarea><div class="spread"><small>${terms[term - 1]} · ${list.length} 份课程资料</small><div class="row"><button value="search">${icon("find")}只查原文</button><button value="ask" class="primary">${icon("spark")}提问</button></div></div></form>
 ${examplesHere.length ? `<div class="row samples wrap"><small>试一试</small>${examplesHere.map((q) => button("example", esc(q), q)).join("")}</div>` : ""}</div>
 <section id="response">${task ? answer() : ""}</section>
 ${
   task
     ? ""
     : `<div class="spread space"><h2>课程资料</h2>${button("tab", "查看全部 " + icon("arrow"), "课程资料", "link")}</div>
 <div class="tiles">${[...kinds, "期末讲义"].map((k, i) => button(k === "期末讲义" ? "tab" : "kind", `<span class="icon ${["", "green", "amber", "purple", "", "green"][i]}">${icon(["slides", "book", "quiz", "graph", "note", "spark"][i])}</span><span>${kindLabel(k)}<small>${i === 5 ? "仅自己可见" : list.filter((d) => d.kind === k).length + (k === "笔记" ? " 份 · 私人" : " 份")}</small></span>`, k, "card tile")).join("")}</div>${resumeLink()}`
 }`;
}
function resumeLink() {
  const rec = JSON.parse(
    localStorage.getItem(user + "-" + course.id) || "null",
  );
  const d = currentDocs().find((x) => x.id === rec?.id);
  return d
    ? `<div class="space spread wrap resume"><h3>继续阅读</h3>${button("read", esc(d.title) + " · " + esc(rec.loc) + " →", d.id + ":" + rec.page, "link")}</div>`
    : "";
}
function library() {
  const list = currentDocs().filter((d) => !filter || filter === d.kind);
  return `<div class="spread wrap"><h2>${filter ? kindLabel(filter) : "全部资料"} · ${list.length}</h2>${button("note", icon("note") + "写笔记", "", "outline")}</div><small>${filter === "笔记" ? "笔记仅自己可见" : "课程发布的资料供本课成员阅读，个人导入的文件仅自己可见。"}</small><div class="filters">${["", ...kinds].map((k) => button("kind", kindLabel(k) || "全部", k, filter === k ? "active" : "")).join("")}</div>
 ${list.length ? `<div class="card">${list.map((d) => `<div class="item spread"><div>${button("read", esc(d.title), d.id, "title")}<div><small>${d.kind} · ${lessonLabel(d)}${d.problem_count ? d.problem_count + " 题 · " : ""}${["pdf", "pptx", "ppt", "md"].includes(d.ext) ? d.ext.toUpperCase() + " · " : ""}v${d.ver} · ${d.owner ? "仅自己可见" : "本课共享"}</small></div></div><div class="row">${d.owner ? button("remove", "删除", d.id, "danger") : ""}${button("read", d.problem_count ? "开始练习 →" : "阅读 →", d.id, "link")}</div></div>`).join("")}</div>` : empty("暂无这类资料", filter === "笔记" ? "可以直接写一篇自己的笔记。" : "可通过「导入资料」添加自己的学习文件。")}${resumeLink()}`;
}
function answer() {
  const t = task,
    live = t.state === "answered" && !t.stale;
  const cite = markup(t.answer).replace(/\[(\d+)\]/g, (s, n) =>
    button("cite", s, n, "cite"),
  );
  return `<div class="spread space wrap"><h2 class="question">${esc(t.question)}</h2>${button("clear", "收起结果", "", "link")}</div>
 <div class="card stack"><div class="spread wrap"><strong>${esc(stateText[t.state] || "任务中断，请重试")}</strong>${t.stale ? '<span class="pill amber">已停用 · 历史快照</span>' : ""}</div>
 ${cite ? `<div class="answer">${cite}</div>` : ""}
 <div class="row wrap">${live ? button("jump", "开始自测 · 5 题", "", "primary") + button("pin", t.pinned ? "取消复习标记" : "标为复习要点", "", "outline") + button("follow", "继续追问", "", "outline") : ""}${!["withdrawn", "running"].includes(t.state) ? button("retry", live ? "重新回答" : t.state === "found" ? "根据原文回答" : "重新查询", "", "link") : ""}</div></div>
 ${t.refs.length ? `<h2 class="space">原文依据 · ${t.refs.length}</h2><div class="card">${t.refs.map((r, i) => `<div id="ref${i + 1}" class="item"><div class="row wrap"><span class="pill ${r.course === course.id ? "" : "green"}">${terms[r.term - 1]} · ${esc(r.name)}</span><small>${r.course === course.id ? "主课" : "关联原理"}${r.owner ? " · 个人资料" : ""}${r.state === "stopped" ? " · 已停用快照" : ""}</small></div><h3>[${i + 1}] ${esc(r.title)} · v${r.ver} · ${esc(r.loc)}</h3><div class="quote">${markup(r.text)}</div><div class="row wrap">${r.state === "live" ? button("read", "打开原页", r.id + ":" + r.page, "link") : ""}${!r.owner ? button("feedback", "反馈这条引用", r.page) : ""}</div></div>`).join("")}</div>` : ""}
 ${live ? `<div id="practice" class="space">${result ? quizResult(result) : "正在整理五道题…"}</div>` : ""}`;
}
function quizForm(q) {
  return `<form class="card stack" id="quiz"><h2>随堂自测 · 5 题</h2><small>先作答，再对照原文。留空可跳过。</small>${q.items.map((x, i) => `<label><span>${i + 1}. ${esc(x.kind)} · ${markup(x.title)}</span>${x.choices.length ? `<select name="a${i}"><option value="">请选择</option>${select(x.choices)}</select>` : `<textarea name="a${i}" rows="${i === 1 ? 1 : 2}" maxlength="1000"></textarea>`}</label>`).join("")}<button class="primary">提交并查看解析</button></form>`;
}
function quizResult(q) {
  return `<div class="card stack"><div class="spread"><h2>自测解析</h2>${button("again", "再练一次", "", "outline")}</div>${q.items.map((x, i) => `<div class="item stack"><h3>${i + 1}. ${markup(x.title)}</h3><div>你的回答 · ${(x.choices?.length ? markup(q.answers[i]) : esc(q.answers[i])) || "跳过"}　<span class="pill ${q.grades[i] === "掌握" ? "green" : "amber"}">${q.grades[i]}</span></div><p>${i < 2 ? "正确答案" : "参考要点"}　${markup(x.answer)}</p><div class="row wrap">${button("cite", "核对原文", task.refs.findIndex((r) => r.page === x.page) + 1, "link")}${i >= 2 && q.grades[i] !== "跳过" ? ["掌握", "复习"].map((g) => button("grade", "自评 · " + g, i + ":" + g, "outline")).join("") : ""}</div></div>`).join("")}</div>`;
}
function historyList(items) {
  return items.length
    ? `<div class="card">${items.map((t) => `<div class="item spread"><div>${button("task", esc(t.question), t.id, "title")}<div><small>${timing(t.started)} · ${t.stale ? "历史快照" : esc(stateText[t.state])}${t.pinned ? " · 已标记" : ""}</small></div></div>${button("delete", "删除", t.id, "danger")}</div>`).join("")}</div>`
    : empty("还没有问答记录", "本课的提问和检索仅在这里对你可见。");
}
function studyAnswer(text) {
  const lines = text
    .replace(/^\s*答\s*[:：]\s*/, "")
    .trim()
    .split(/\n+/)
    .filter(Boolean);
  return `<div class="study-answer">${lines.map((line, i) => `<p>${i === 0 ? "<strong>答：</strong>" : ""}${markup(line)}</p>`).join("")}</div>`;
}
function lessonLabel(d) {
  return d.chapter && d.kind === "课件" ? "第 " + d.chapter + " 章 · " : "";
}
function guide(data) {
  const recall = (
    t,
  ) => `<details class="item"><summary>${t.pinned ? "★ " : ""}${t.parent ? "追问 · " : ""}${esc(t.question)}</summary>${studyAnswer(t.answer)}
 <small>${timing(t.started)} · ${t.grades.length ? "自测结果　" + t.grades.join(" / ") : "来自我的问答"}</small><div>${button("task", "核对原文与练习 →", t.id, "link")}</div></details>`;
  const groups = new Map();
  for (const t of data.items) {
    const p = data.items.find((v) => v.id === t.parent) || t;
    const id = p.refs[Number(p.answer.match(/\[(\d+)\]/)?.[1] || 1) - 1]?.id;
    if (!groups.has(id)) groups.set(id, []);
    groups.get(id).push(t);
  }
  const chapters = data.sections
    .map((s, i) => {
      const qs = groups.get(s.id) || [];
      groups.delete(s.id);
      return `<section id="section${i}" class="card stack"><div class="spread wrap"><h3>${lessonLabel(s)}${esc(s.title)} · v${s.ver}</h3>${button("read", "阅读资料 →", s.id, "link")}</div>
  ${qs.length ? `<div><span class="pill green">我的问题与练习</span>${qs.map(recall).join("")}</div>` : ""}
  <div>${s.outline.length ? "" : "<small>可打开原页阅读，针对这份资料的个人问答会归入本节。</small>"}${s.outline.map((p, j) => `<details class="item recall" ${j === 0 ? "open" : ""}><summary>${j + 1}. ${markup(p.prompt)}</summary>${studyAnswer(p.summary)}${button("read", s.kind === "公开习题" ? "做一道练习 →" : "查看" + esc(p.loc), s.id + ":" + p.id, "link")}</details>`).join("")}</div></section>`;
    })
    .join("");
  return `<div class="stack"><div class="panel stack"><h2>${esc(course.name)} · 期末讲义</h2><p>${data.sections.length} 份资料　${data.items.length} 条问答　${data.items.filter((x) => x.pinned).length} 个复习标记</p>
 <select id="chapters" aria-label="讲义目录"><option value="">跳转到章节</option>${data.sections.map((s, i) => `<option value="${i}">${lessonLabel(s)}${esc(s.title)}</option>`).join("")}</select></div>
 ${
   data.items.some((t) => t.pinned)
     ? `<div class="card"><h3>★ 复习要点</h3>${data.items
         .filter((t) => t.pinned)
         .map(recall)
         .join("")}</div>`
     : ""
 }
 ${chapters || empty("还没有可整理的资料", "导入课件后，可在这里复习课程要点及个人问答。")}${groups.size ? `<div class="card"><h3>跨课程回顾</h3>${[...groups.values()].flat().map(recall).join("")}</div>` : ""}</div>`;
}
function management() {
  const list = managed.filter((d) => d.course === course.id);
  return `<div class="spread wrap"><h2>资料版本 · ${list.length}</h2>${button("reload", "刷新", "", "outline")}</div><div class="space"></div>${
    list.length
      ? `<div class="card">${list
          .map(
            (
              d,
            ) => `<div class="item stack"><div><div class="row wrap"><h3>${esc(d.title)} · v${d.ver}</h3><span class="pill ${d.state === "live" ? "green" : "amber"}">${titleState[d.state]}</span></div><small>${d.kind} · 资料 ID ${d.family.slice(0, 8)} · ${esc(d.source)}${d.tries ? " · 已尝试 " + d.tries + " 次" : ""}</small>${d.reason ? `<p>${esc(d.reason)}</p>` : ""}</div>
 <div class="row wrap">${["ready", "live"].includes(d.state) ? button("read", d.state === "ready" ? "预览与发布" : "查看原文", d.id, "outline") : ""}${d.state === "failed" ? button("process", "重新处理", d.id, "link") : ""}${d.state === "live" ? button("stop", "停用", d.id) : ""}${d.state !== "withdrawn" ? button("withdraw", "撤回", d.id, "danger") : ""}</div></div>`,
          )
          .join("")}</div>`
      : empty("还没有上传资料")
  }`;
}
function feedback(items) {
  const list = items.filter((f) => f.course === course.id);
  return list.length
    ? `<div class="card">${list
        .map((f) => {
          const d = (admin ? managed : docs).find((x) => x.id === f.doc);
          return `<div class="item stack"><div class="row wrap"><span class="pill">${f.status}</span><small>${timing(f.updated)}</small>${d?.state === "live" || (d && !admin) ? button("read", esc(d.title) + " · v" + d.ver + " →", f.doc + ":" + f.page, "link") : "历史引用"}</div><p>${esc(f.comment)}</p>${f.reply ? `<p class="quote">处理意见　${esc(f.reply)}</p>` : ""}<div>${admin ? button("resolve", "填写处理意见", f.id, "outline") : button("task", "回看问题", f.task, "link")}</div></div>`;
        })
        .join("")}</div>`
    : empty(
        "本课暂无反馈",
        admin
          ? "学生对共享资料的引用反馈会出现在这里。"
          : "打开问答结果，在原文下方提交反馈。",
      );
}
function bookmark(id) {
  const p = reading.pages.find((p) => p.id == id);
  if (p)
    localStorage.setItem(
      user + "-" + reading.course,
      JSON.stringify({
        page: p.id,
        id: reading.id,
        loc: p.loc.split(" · ").pop(),
      }),
    );
}
function upload(note) {
  modal(
    note ? "写笔记" : admin ? "上传课程资料" : "导入个人资料",
    `<form id="upload" class="stack"><small>${esc(course.name)} · ${admin ? "同分类同名文件将建立新版本，预览后发布。" : "导入的个人文件仅自己可见。共享版由管理员发布。"}</small>
 <label>标题<input required name="title" maxlength="90"></label>${note ? '<label>笔记内容<textarea required rows="7" name="note"></textarea></label>' : `<label>分类<select name="kind">${select(admin ? kinds.slice(0, 4) : kinds, filter)}</select></label><label>文件 · 20 MB 以内<input required type="file" name="file" accept=".pptx,.pdf,.txt,.md"></label><small>支持 PPTX、文本型 PDF、UTF-8 编码的 TXT 或 Markdown。</small>`}
 ${admin ? '<label>资料来源与授权范围<input required name="source" maxlength="240"></label>' : ""}<button class="primary">${note ? "保存笔记" : "开始导入"}</button></form>`,
  );
}
function confirmForm(action, id, title, body) {
  modal(
    title,
    `<form id="confirm" class="stack" data-action="${action}" data-key="${id}">${body}<button class="primary">确认${title}</button></form>`,
  );
}
async function reload() {
  task = result = null;
  await refresh();
  await show();
}
function toAnswer() {
  document.getElementById("response")?.scrollIntoView({ block: "start" });
}
async function ask(q, mode, parent) {
  if (!q.trim()) throw Error("请输入问题");
  const n = ++epoch;
  $("#response").innerHTML =
    '<div class="card space" role="status">正在查找原文并核对资料版本…</div>';
  const data = {
    q,
    mode,
    course: course.id,
    key: crypto.randomUUID(),
    parent: parent || "",
  };
  let answer;
  try {
    answer = await api("qa/ask", data);
  } catch (e) {
    if (n !== epoch) return;
    if (e instanceof TypeError) answer = await api("qa/ask", data);
    else {
      $("#response").innerHTML = "";
      throw e;
    }
  }
  if (n !== epoch) return;
  task = answer;
  result = null;
  await show();
  toAnswer();
}
async function action(a, id) {
  switch (a) {
    case "account":
      return login(id);
    case "close":
      dialog.close();
      dialog.innerHTML = "";
      return;
    case "logout":
      await api("logout", {});
      accountEvents.postMessage("logout");
      return login();
    case "course":
      await refresh();
      return choose(id);
    case "tab":
      filter = "";
      await refresh();
      if (task) {
        try {
          task = await api("qa/task/" + task.id);
        } catch {
          task = null;
        }
      }
      result = null;
      return show(id);
    case "kind":
      filter = id;
      return show("课程资料");
    case "reload":
      return reload();
    case "add":
      return modal(
        "添加课程",
        `<form id="add" class="stack"><label>开课学期<select name="term">${termOptions(term)}</select></label><label>课程名称<input name="name" maxlength="40" required></label><button class="primary">添加到我的课程</button></form>`,
      );
    case "upload":
      return upload(false);
    case "note":
      return upload(true);
    case "read":
      return read(id);
    case "bookmark":
      bookmark(id);
      dialog.close();
      toast("已记住阅读位置");
      return show();
    case "example":
      $("#ask textarea").value = id;
      $("#ask textarea").focus();
      return;
    case "clear":
      task = result = null;
      return show();
    case "follow":
      $("#ask textarea").placeholder = "针对上一个问题继续提问…";
      $("#ask").dataset.parent = task.id;
      $("#ask textarea").focus();
      return;
    case "retry":
      return ask(task.question, "ask", task.id);
    case "task":
      task = await api("qa/task/" + id);
      result = null;
      await show("学习首页");
      return toAnswer();
    case "pin":
      await api("qa/pin/" + task.id, { pinned: !task.pinned });
      task.pinned = !task.pinned;
      $("[data-do=pin]").textContent = task.pinned
        ? "取消复习标记"
        : "标为复习要点";
      return;
    case "jump":
      $("#practice")?.scrollIntoView();
      return;
    case "cite":
      $("#ref" + id)?.scrollIntoView({ block: "center" });
      $("#ref" + id)?.animate(
        [{ background: "#d6e7ff" }, { background: "white" }],
        1300,
      );
      return;
    case "grade": {
      const [i, grade] = id.split(":");
      result = await api("study/grade/" + result.id, { index: +i, grade });
      $("#practice").innerHTML = quizResult(result);
      toast("已同步到期末讲义");
      return;
    }
    case "again":
      result = null;
      $("#practice").innerHTML = quizForm(await api("study/quiz/" + task.id));
      return;
    case "feedback":
      return confirmForm(
        a,
        id,
        "提交反馈",
        '<label>原文是否支持回答？<select name="verdict"><option>不支持</option><option>支持</option></select></label><label>补充说明（选填）<textarea name="comment" maxlength="480"></textarea></label><small>只向资料管理员发送引用位置及你的意见。</small>',
      );
    case "resolve":
      return confirmForm(
        a,
        id,
        "处理反馈",
        `<label>结论<select name="status">${select(["已修正", "保留并说明理由", "待资料负责人确认"])}</select></label><label>说明<textarea name="reply" maxlength="500" required></textarea></label>`,
      );
    case "process": {
      const r = await api("catalog/change/" + id, { action: "retry" });
      toast(r.reason || "已处理");
      return reload();
    }
    case "delete":
      return confirmForm(
        a,
        id,
        "删除问答",
        "这条问答及对应的个人练习和反馈会一并删除。",
      );
    case "remove":
      return confirmForm(
        a,
        id,
        "删除资料",
        "资料将永久删除，相关回答及练习也将失效。",
      );
    case "withdraw":
    case "stop":
      return confirmForm(
        a,
        id,
        a === "stop" ? "停用" : "撤回",
        `<p>${a === "stop" ? "停止新检索，历史引用保留受限快照。" : "撤回后原文及相关历史回答将被屏蔽并清理，操作不可逆。"}</p><label>原因<textarea required name="reason" maxlength="200"></textarea></label>`,
      );
  }
}
async function submit(f, btn) {
  const fd = new FormData(f),
    data = Object.fromEntries(fd);
  switch (f.id) {
    case "login":
      const me = await api("login", data);
      accountEvents.postMessage("switch");
      return enter(me);
    case "ask":
      return ask(data.q, btn?.value || "ask", f.dataset.parent);
    case "quiz": {
      result = await api("study/quiz/" + task.id, {
        key: crypto.randomUUID(),
        answers: Array.from({ length: 5 }, (_, i) => data["a" + i]),
      });
      $("#practice").innerHTML = quizResult(result);
      $("#practice").scrollIntoView();
      return;
    }
    case "add": {
      const r = await api("catalog/courses", {
        term: +data.term,
        name: data.name,
      });
      term = +data.term;
      dialog.close();
      await refresh();
      return choose(r.id);
    }
    case "publish":
      await api("catalog/change/" + f.dataset.key, {
        action: "publish",
        expected: f.dataset.current || null,
        preview: true,
      });
      break;
    case "upload": {
      const file = data.file || new File([data.note], "note.txt");
      if (file.size > 20 * 1024 ** 2) throw Error("文件超过 20 MB");
      const encoded = await new Promise((ok, bad) => {
        const reader = new FileReader();
        reader.onload = () => ok(reader.result.split(",")[1]);
        reader.onerror = bad;
        reader.readAsDataURL(file);
      });
      const r = await api("catalog/upload", {
        kind: data.kind || "笔记",
        title: data.title,
        source: data.source || "",
        ext: file.name.split(".").pop(),
        file: encoded,
        course: course.id,
      });
      if (r.reason) {
        if (admin) await reload();
        throw Error(r.reason);
      }
      if (!admin) {
        filter = data.kind || "笔记";
        tab = "课程资料";
      }
      break;
    }
    case "confirm": {
      const { action: a, key } = f.dataset;
      if (a === "delete") await api("qa/delete/" + key, {});
      else if (a === "resolve") await api("study/resolve/" + key, data);
      else if (a === "feedback") {
        await api("study/feedback/" + task.id, {
          page: +key,
          comment: data.verdict + "　" + data.comment,
        });
        dialog.close();
        toast("反馈已提交，可在对应课程的引用反馈中查看");
        return;
      } else
        await api("catalog/change/" + key, {
          action: a === "remove" ? "withdraw" : a,
          reason: data.reason || "本人删除",
        });
      break;
    }
  }
  dialog.close();
  dialog.innerHTML = "";
  await reload();
  toast("操作成功");
}
document.addEventListener("click", async (e) => {
  const b = e.target.closest("button[data-do]");
  if (!b) return;
  b.disabled = true;
  try {
    await action(b.dataset.do, b.dataset.id);
  } catch (e) {
    error(e);
  } finally {
    b.disabled = false;
  }
});
document.addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target,
    bs = f.querySelectorAll("button");
  bs.forEach((b) => (b.disabled = true));
  try {
    await submit(f, e.submitter);
  } catch (e) {
    error(e);
  } finally {
    bs.forEach((b) => (b.disabled = false));
  }
});
document.addEventListener("change", (e) => {
  const { id, value } = e.target;
  if (id === "term") {
    term = +value;
    choose().catch(error);
  }
  if (id === "chapters" && value !== "")
    $("#section" + value)?.scrollIntoView();
});
document.addEventListener("keydown", (e) => {
  if (
    e.target.closest("#ask") &&
    e.key === "Enter" &&
    !e.shiftKey &&
    !e.isComposing
  ) {
    e.preventDefault();
    const b = $("#ask .primary");
    if (!b.disabled) b.click();
  }
});
fetch("/health")
  .then((r) => r.json())
  .then((info) => {
    protectedMode = info.protected;
    return api("me");
  })
  .then(enter)
  .catch((e) => {
    if (!$("#login")) {
      login();
      error(e);
    }
  });
