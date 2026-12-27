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
  chevron: "M6 9l6 6 6-6",
  trash:
    "M3 6h18M9 6V3h6v3M5 6l1 14a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1l1-14M10 10v7m4-7v7",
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
  running: "正在检索资料…",
  queued: "回答已排队，可先阅读原文。完成后会自动显示，也可稍后从历史问答查看。",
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
let demoLogin = false;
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
 <label>密码<input required name="password" type="password" autocomplete="${demoLogin ? "off" : "current-password"}" value="${demoLogin ? "123456" : ""}" placeholder="输入此账号的本机密码"></label>
 ${protectedMode ? (demoLogin ? "" : '<label>组内课程密钥<input required name="course_key" type="password" autocomplete="off" placeholder="输入启动时使用的课程密钥"></label>') : "<small>公开示例模式 · 组内资料已锁定</small>"}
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
function courseRow(c) {
  const count = docs.filter((d) => d.course === c.id).length;
  const active = c.id === course?.id;
  const label = button(
    "course",
    `<span class="icon">${icon({ cc: "cloud", se: "code", cv: "image", fa: "graph" }[c.id])}</span><span>${esc(c.name)}<small>${count} 份资料</small></span>`,
    c.id,
    active ? "active" : "",
  );
  if (!c.can_delete || admin) return label;
  const hint = esc("删除课程「" + c.name + "」");
  return `<div class="personal-course${active ? " selected" : ""}">${label}<button type="button" data-do="remove-course" data-id="${esc(c.id)}" class="remove-course" title="${hint}" aria-label="${hint}">${icon("trash")}</button></div>`;
}
function frame() {
  const list = courses.filter((c) => c.term === term);
  const tabs = admin
    ? ["资料管理", "知识图谱", "班级分析", "引用反馈"]
    : [
        "学习首页",
        "课程资料",
        "期末讲义",
        "学习分析",
        "知识图谱",
        "历史问答",
        "引用反馈",
      ];
  app.innerHTML = `<header>${brand}<div class="row"><span class="avatar">${admin ? "管" : "学"}</span><small>${admin ? "课程管理员" : user === "peer" ? "学生 B" : "学生 A"}</small>${button("logout", "退出")}</div></header>
 <div class="layout"><aside><select id="term" aria-label="切换学期">${termOptions(term)}</select><div class="spread"><strong>我的课程</strong><small>${list.length} 门</small></div>
 <div class="nav">${list.map(courseRow).join("")}</div>
 ${admin ? "" : button("add", icon("plus") + "添加课程", "", "add")}</aside>
 <main>${course ? `<div class="spread wrap"><h1>${esc(course.name)}</h1>${button("upload", icon("plus") + (admin ? "上传版本" : "导入资料"), "", "outline")}</div><div class="tabs">${tabs.map((t) => button("tab", t, t, tab === t ? "active" : "")).join("")}</div><div id="page">正在读取…</div>` : empty("这个学期还没有课程", admin ? "切换学期查看已有课程。" : "点击「添加课程」建立自己的学习空间。")}</main></div>`;
}
async function followAnswer(id, version) {
  let delay = 1500;
  while (version === epoch && task?.id === id) {
    await new Promise((resolve) => setTimeout(resolve, delay + Math.random() * 1000));
    if (version !== epoch || task?.id !== id) return;
    try {
      const current = await api("qa/task/" + id);
      if (version !== epoch || task?.id !== id) return;
      if (!["running", "queued"].includes(current.state)) {
        task = current;
        result = null;
        const draft = $("#ask textarea")?.value;
        const rendering = show();
        if (task?.id === id && draft && $("#ask textarea"))
          $("#ask textarea").value = draft;
        await rendering;
        return;
      }
    } catch (e) {
      if (version !== epoch || !user) return;
    }
    delay = Math.min(15000, delay * 1.6);
  }
}
async function show(t = tab) {
  tab = t;
  const n = ++epoch;
  frame();
  if (!course) return;
  let html = "";
  if (t === "学习首页") {
    html = home();
    if (!task)
      api("study/insights/" + course.id)
        .then((data) => {
          if (n === epoch && $("#continue"))
            $("#continue").innerHTML = homeReview(data);
        })
        .catch(() => {});
  }
  if (t === "课程资料") html = library();
  if (t === "资料管理") html = management();
  if (t === "期末讲义") {
    const data = await api("study/guide/" + course.id);
    if (n !== epoch) return;
    html = guide(data);
  }
  if (t === "知识图谱") {
    const data = await api("catalog/graph/" + course.id);
    if (n !== epoch) return;
    html = graphView(data);
  }
  if (t === "学习分析")
    html = personalView(await api("study/insights/" + course.id));
  if (t === "班级分析") html = classView(await api("study/class/" + course.id));
  if (t === "历史问答")
    html = historyList((await api("qa/history/" + course.id)).items);
  if (t === "引用反馈") html = feedback((await api("study/feedback")).items);
  if (n !== epoch) return;
  $("#page").innerHTML = html;
  if (t === "学习首页" && ["running", "queued"].includes(task?.state))
    followAnswer(task.id, n);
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
 <div id="continue"></div><section id="response">${task ? answer() : ""}</section>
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
 <div class="card stack"><div class="spread wrap"><strong>${t.id.startsWith("demo") ? "模拟问答 · " : ""}${esc(stateText[t.state] || "任务中断，请重试")}</strong>${t.stale ? '<span class="pill amber">已停用 · 历史快照</span>' : ""}</div>
 ${cite ? `<div class="answer">${cite}</div>` : ""}${explanation(t)}
 <div class="row wrap">${live ? button("jump", "开始自测 · 5 题", "", "primary") + button("follow", "继续追问", "", "outline") : ""}${!["withdrawn", "running", "queued"].includes(t.state) ? button("retry", live ? "重新回答" : t.state === "found" ? "根据原文回答" : "重新查询", "", "link") : ""}</div></div>
 ${t.refs.length ? `<h2 class="space">原文依据 · ${t.refs.length}</h2><div class="card">${t.refs.map((r, i) => `<div id="ref${i + 1}" class="item"><div class="row wrap"><span class="pill ${r.course === course.id ? "" : "green"}">${terms[r.term - 1]} · ${esc(r.name)}</span><small>${r.course === course.id ? "主课" : "关联原理"}${r.match ? " · " + esc(r.match) : ""}${r.owner ? " · 个人资料" : ""}${r.state === "stopped" ? " · 已停用快照" : ""}</small></div><h3>[${i + 1}] ${esc(r.title)} · v${r.ver} · ${esc(r.loc)}</h3><div class="quote">${markup(r.text)}</div><div class="row wrap">${r.state === "live" ? button("read", "打开原页", r.id + ":" + r.page, "link") : ""}${!r.owner ? button("feedback", "反馈这条引用", r.page) : ""}</div></div>`).join("")}</div>` : ""}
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
    ? `<div class="card">${items.map((t) => `<div class="item spread"><div>${button("task", esc(t.question), t.id, "title")}<div><small>${t.id.startsWith("demo") ? "模拟记录 · " : ""}${timing(t.started)} · ${t.stale ? "历史快照" : esc(stateText[t.state])}</small></div></div>${button("delete", "删除", t.id, "danger")}</div>`).join("")}</div>`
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
  const progress = data.progress;
  const sections = new Map(
    data.sections.map((s) => [s.id, { ...s, questions: [], errors: [] }]),
  );
  function section(id) {
    if (!sections.has(id))
      sections.set(id, {
        id,
        title: "跨课程回顾",
        questions: [],
        errors: [],
        outline: [],
      });
    return sections.get(id);
  }
  for (const t of data.items) {
    const p = data.items.find((v) => v.id === t.parent) || t;
    const id = (
      p.refs[Number(p.answer.match(/\[(\d+)\]/)?.[1] || 1) - 1] || p.refs[0]
    ).id;
    section(id).questions.push(t);
  }
  for (const m of progress.mistakes) section(m.doc).errors.push(m);
  const list = [...sections.values()].filter(
    (s) => s.outline.length || s.questions.length || s.errors.length,
  );
  const badge = (text, teacher = false) =>
    `<span class="pill ${teacher ? "green" : ""}">${esc(text)}</span>`;
  function wholeSectionSource(s) {
    if (!s.outline.length || s.questions.length || s.errors.length) return "";
    const name = s.outline[0].sources.find((v) => v.includes("教师"));
    return name && s.outline.every((p) => p.sources.includes(name)) ? name : "";
  }
  function render(s) {
    const common = wholeSectionSource(s);
    let n = 0;
    const summary = (title, tags) =>
      `<summary><span>${++n}. ${markup(title)}</span> ${tags}</summary>`;
    const key = (t) => t.trim().replace(/[？?。！! ]+$/, "");
    const duplicates = new Set();
    const cards = s.outline
      .map((p) => {
        const related = s.questions.find(
          (t) => key(t.question) === key(p.prompt),
        );
        if (related) duplicates.add(related.id);
        const teacher = p.sources.find((v) => v.includes("教师"));
        const personal = p.sources
          .filter((v) => v !== teacher)
          .map((v) => v.replace(/^我的/, ""))
          .join("、");
        const tags =
          (teacher && !common ? badge(teacher, true) : "") +
          (personal
            ? badge(
                (p.ai ? "AI 整理 · " : teacher ? "关联" : "我的") + personal,
              )
            : "");
        return `<details class="item recall ${related ? "guide-question" : ""}">${summary(p.prompt, tags + (related ? badge("已提问 " + related.ask_count + " 次") : ""))}
        ${studyAnswer(p.summary)}
        <div class="row wrap">${button("read", "查看" + esc(p.loc), s.id + ":" + p.id, "link")}${related ? button("task", "回看问答", related.id, "link") : ""}</div></details>`;
      })
      .join("");
    const questions = s.questions
      .filter((t) => !duplicates.has(t.id))
      .map(
        (t) =>
          `<details class="item guide-question">${summary((t.parent ? "追问 · " : "") + t.question, badge(t.ask_count > 1 ? "已提问 " + t.ask_count + " 次" : "我的问答"))}
      ${studyAnswer(t.answer)}
      <small>${t.id.startsWith("demo") ? "模拟记录 · " : ""}最近提问 ${timing(t.started)}${t.grades.length ? " · 最近自测　" + t.grades.join(" / ") : ""}</small>
      <div>${button("task", "核对原文与练习 →", t.id, "link")}</div></details>`,
      )
      .join("");
    const errors = s.errors
      .map(
        (
          x,
        ) => `<details class="item guide-mistake">${summary(x.title, badge(x.state === "已订正" ? "已订正" : x.kind + " · 需巩固", x.state === "已订正"))}
      <article><small>${x.demo ? "模拟记录 · " : ""}${esc(x.source)} · ${x.tries} 次作答</small>
      ${studyAnswer([x.answer, x.hint !== x.answer ? x.hint : ""].filter(Boolean).join("\n"))}
      ${x.task ? button("retry-quiz", "再练这道题", x.task + ":" + x.idx, "outline") : button("read", "重新作答", x.doc + ":" + x.page, "outline")}</article></details>`,
      )
      .join("");
    return cards + questions + errors;
  }
  const label = (s) => lessonLabel(s) + esc(s.title);
  const chapters = list
    .map(
      (s, i) =>
        `<section id="section${i}" class="card stack guide-section"><div class="spread wrap"><h3>${label(s)}${s.ver ? " · v" + s.ver : ""} ${wholeSectionSource(s) ? badge(wholeSectionSource(s), true) : ""}</h3>${s.ver ? button("read", "阅读资料 →", s.id, "link") : ""}</div><div>${render(s)}</div></section>`,
    )
    .join("");
  return `<div class="stack"><div class="panel stack"><div class="spread wrap"><h2>${esc(course.name)} · 期末讲义</h2>${button("tab", "学习分析 →", "学习分析", "link")}</div>
  <small>${progress.asks} 条问答　${progress.mistakes.filter((x) => x.state === "需巩固").length} 题需巩固　${progress.mistakes.filter((x) => x.state === "已订正").length} 题已订正</small>
  ${list.length ? `<select id="chapters" aria-label="讲义目录"><option value="">跳转到章节</option>${list.map((s, i) => `<option value="${i}">${label(s)}</option>`).join("")}</select>` : ""}</div>
  ${chapters || empty("本课还没有复习内容", "提问、订正错题或写下笔记后，讲义会自动整理。教师划定的重点也会显示在这里。")}</div>`;
}

async function editFocus(id) {
  const doc = await api("catalog/focus/" + id);
  modal(
    "划重点 · " + doc.title + " v" + doc.ver,
    `<form class="stack" id="teacher-focus" data-key="${esc(id)}">
  <label>选择原文位置<select name="page">${doc.pages.map((p) => `<option value="${p.id}">${esc(p.loc)}${p.focus ? (p.sample ? " · 模拟重点" : " · 已划重点") : p.prompt ? " · 有参考问答" : ""}</option>`).join("")}</select></label>
  <details><summary>核对原文节选</summary><p id="focus-text"></p></details>
  <label>复习问题<input required maxlength="180" name="prompt" placeholder="希望学生掌握什么？"></label>
  <label>要点讲解<textarea required rows="5" maxlength="2000" name="summary" placeholder="说明结论、条件和容易混淆的地方"></textarea></label>
  <small id="focus-status"></small>
  <div class="row wrap"><button class="primary" value="save">保存重点</button><button class="danger" value="remove" formnovalidate>取消划重点</button></div></form>`,
  );
  const form = $("#teacher-focus"),
    select = form.elements.page;
  const update = () => {
    const p = doc.pages[select.selectedIndex];
    $("#focus-text").textContent =
      p.excerpt || "本页为图片，请在资料管理中查看原文。";
    form.elements.prompt.value = p.focus || p.prompt || "";
    form.elements.summary.value = p.explanation || p.summary || "";
    form.querySelector('button[value="remove"]').hidden = !p.focus;
    $("#focus-status").textContent =
      (p.sample
        ? "当前为模拟教师重点。"
        : !p.focus && p.prompt
          ? "已填入参考问答，保存后生效。"
          : "") + "保存后，本课学生可在期末讲义中查看。";
  };
  const entry =
    doc.pages.find((p) => p.focus) ||
    doc.pages.find((p) => p.prompt) ||
    doc.pages[0];
  select.value = String(entry.id);
  select.onchange = update;
  update();
}

function versionControls(d) {
  const buttons = [];
  if (d.state === "live")
    buttons.push(
      button("read", "查看原文", d.id, "link"),
      button("stop", "停用", d.id),
    );
  if (d.state === "ready")
    buttons.push(button("read", "预览与发布", d.id, "link"));
  if (d.state === "failed")
    buttons.push(button("process", "重新处理", d.id, "link"));
  if (d.state !== "withdrawn")
    buttons.push(button("withdraw", "撤回", d.id, "danger"));
  return `<div class="version-line spread wrap">
   <div><div class="row wrap"><strong>v${d.ver}</strong><span class="pill ${d.state === "live" ? "green" : d.state === "withdrawn" || d.state === "stopped" ? "muted-state" : "amber"}">${titleState[d.state]}</span><small>${d.ext ? esc(d.ext.toUpperCase()) + " · " : ""}${d.created ? timing(d.created) : ""}${d.tries > 1 ? " · 已尝试 " + d.tries + " 次" : ""}</small></div>
   <small>来源　${esc(d.source)}</small>${d.reason ? `<p>${esc(d.reason)}</p>` : ""}</div>
   <div class="row wrap">${buttons.join("")}</div></div>`;
}
function materialRow(versions) {
  versions.sort((a, b) => b.ver - a.ver);
  const latest = versions[0],
    current = versions.find((d) => d.state === "live");
  const pending = versions.filter((d) =>
    ["ready", "failed", "pending", "processing"].includes(d.state),
  );
  const pendingLabel =
    pending.length === 1
      ? `v${pending[0].ver} ${titleState[pending[0].state]}`
      : `${pending.length} 个版本待处理`;
  const action =
    pending.find((d) => d.state === "ready") ||
    pending.find((d) => d.state === "failed");
  const recordId = "versions-" + latest.family;
  return `<article class="item material">
    <div class="spread wrap">
      <div class="material-label row wrap"><h3>${esc(latest.title)}</h3>
      ${current ? `<span class="pill green">当前 v${current.ver}</span>` : pending.length ? "" : `<span class="pill muted-state">v${latest.ver} ${titleState[latest.state]}</span>`}
      ${pending.length ? `<span class="pill amber">${pendingLabel}</span>` : ""}</div>
      <div class="row wrap material-actions">
      ${current ? button("read", "查看原文", current.id, "link") + button("focus", current.focus_count ? "划重点 · " + current.focus_count : "划重点", current.id, "link") : ""}
      ${action && pending.length === 1 ? button(action.state === "ready" ? "read" : "process", action.state === "ready" ? "预览与发布" : "重新处理", action.id, "outline") : ""}
      <button type="button" data-do="versions" aria-controls="${esc(recordId)}" aria-expanded="false">版本记录 (${versions.length}) ${icon("chevron")}</button></div>
    </div>
    <div class="versions" id="${esc(recordId)}" hidden>${versions.map(versionControls).join("")}</div>
  </article>`;
}
function management() {
  const groups = kinds
    .slice(0, 4)
    .map((kind) => ({ kind, families: new Map() }));
  for (const d of managed) {
    if (d.course !== course.id) continue;
    const group = groups.find((g) => g.kind === d.kind);
    if (!group) continue;
    if (!group.families.has(d.family)) group.families.set(d.family, []);
    group.families.get(d.family).push(d);
  }
  const all = groups.reduce((n, g) => n + g.families.size, 0);
  const categories = [
    { kind: "", count: all },
    ...groups.map((g) => ({ kind: g.kind, count: g.families.size })),
  ];
  const sections = groups.filter(
    (g) => g.families.size && (!filter || filter === g.kind),
  );
  return `<div class="management-toolbar spread wrap"><div class="filters">${categories.map(({ kind, count }) => button("manage-kind", `${kindLabel(kind) || "全部"} · ${count}`, kind, kind === filter ? "active" : "")).join("")}</div>${button("reload", "刷新", "", "outline")}</div>
  <div class="management stack">${sections.map(({ kind, families }) => `<section class="card" data-kind="${kind}"><h2 class="row">${icon({ 课件: "slides", 电子教材: "book", 作业: "note", 公开习题: "quiz" }[kind])}${kindLabel(kind)} <small>${families.size} 份</small></h2>${Array.from(families.values(), materialRow).join("")}</section>`).join("") || empty(filter ? "暂无" + kindLabel(filter) : "还没有上传资料", "点击「上传版本」添加课程资料。")}</div>`;
}
function feedback(items) {
  const list = items.filter((f) => f.course === course.id);
  return list.length
    ? `<div class="card">${list
        .map((f) => {
          const d = (admin ? managed : docs).find((x) => x.id === f.doc);
          return `<div class="item stack"><div class="row wrap"><span class="pill">${f.status}</span><small>${f.id.startsWith("demo") ? "模拟记录 · " : ""}${timing(f.updated)}</small>${d?.state === "live" || (d && !admin) ? button("read", esc(d.title) + " · v" + d.ver + " →", f.doc + ":" + f.page, "link") : "历史引用"}</div><p>${esc(f.comment)}</p>${f.reply ? `<p class="quote">处理意见　${esc(f.reply)}</p>` : ""}<div>${admin ? button("resolve", "填写处理意见", f.id, "outline") : button("task", "回看问题", f.task, "link")}</div></div>`;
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
async function action(a, id, trigger) {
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
    case "manage-kind":
      filter = id;
      return show("资料管理");
    case "versions": {
      const target = document.getElementById(
        trigger.getAttribute("aria-controls"),
      );
      target.hidden = !target.hidden;
      trigger.setAttribute("aria-expanded", String(!target.hidden));
      return;
    }
    case "kind":
      filter = id;
      return show("课程资料");
    case "reload":
      return reload();
    case "remove-course": {
      const selected = courses.find((c) => c.id === id && c.can_delete);
      if (!selected || admin) return;
      const expected = docs
        .filter((d) => d.course === id)
        .map((d) => d.id)
        .sort();
      modal(
        "删除课程",
        `<form class="stack" id="remove-course" data-key="${esc(id)}" data-expected="${esc(JSON.stringify(expected))}">
        <p>确定删除<strong>${esc(terms[selected.term - 1])} · ${esc(selected.name)}</strong>吗？</p>
        <p class="muted">${expected.length ? "本课程的 " + expected.length + " 份资料（含笔记）、" : "本课程的"}问答、复习讲义和自测记录将一并删除，无法恢复。${expected.length ? "其他课程中引用这些资料的回答也将失效。" : ""}</p>
        <div class="row">${button("close", "取消", "", "outline")}<button class="confirm-delete" type="submit">确认删除</button></div></form>`,
      );
      $("#remove-course [data-do=close]").focus();
      return;
    }
    case "add":
      return modal(
        "添加课程",
        `<form id="add" class="stack"><label>开课学期<select name="term">${termOptions(term)}</select></label><label>课程名称<input name="name" maxlength="40" required></label><button class="primary">添加到我的课程</button></form>`,
      );
    case "upload":
      return upload(false);
    case "note":
      return upload(true);
    case "source":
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
    case "focus":
      return editFocus(id);
    case "participate":
      await api("study/participation/" + course.id, { enabled: id === "on" });
      return show();
    case "class-mode":
      $("#page").innerHTML = classView(classData, id === "live");
      return;
    case "explore":
      $("#page").innerHTML = graphView(conceptData, id, true);
      return;
    case "concept":
      $("#page").innerHTML = graphView(conceptData, id, !!conceptData.syllabus);
      return;
    case "topic-search":
      task = result = null;
      await show("学习首页");
      $("#ask textarea").value = id;
      return ask(id, "search");
    case "retry-quiz": {
      const [key, index] = id.split(":");
      task = await api("qa/task/" + key);
      result = null;
      await show("学习首页");
      const field = document.querySelector(
        '#quiz [name="a' + Number(index) + '"]',
      );
      if (field) {
        field.focus();
        field.scrollIntoView({ block: "center" });
      }
      return;
    }
    case "coach": {
      const target = $("#coach-result");
      target.textContent = "正在结合错题和原文整理建议…";
      try {
        const r = await api("study/coach/" + course.id, {});
        target.textContent =
          (r.ai ? "本机 AI · " : "复习提示 · ") + r.source + "\n" + r.tip;
      } catch (err) {
        target.textContent = err.message;
      }
      return;
    }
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
    case "stop": {
      const target = managed.find((d) => d.id === id && d.course === course.id);
      if (!target) throw Error("请刷新后重新选择版本");
      return confirmForm(
        a,
        id,
        a === "stop" ? "停用" : "撤回",
        `<p><strong>${esc(target.title)} · v${target.ver}</strong>　${kindLabel(target.kind)}</p><p>${a === "stop" ? "停止新检索，历史引用保留受限快照。" : "撤回后原文及相关历史回答将被屏蔽并清理，操作不可逆。"}</p><label>原因<textarea required name="reason" maxlength="200"></textarea></label>`,
      );
    }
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
    case "remove-course": {
      const id = f.dataset.key;
      const current = course?.id;
      await api("catalog/courses/" + id + "/delete", {
        confirm: true,
        expected: JSON.parse(f.dataset.expected),
      });
      dialog.close();
      dialog.innerHTML = "";
      try {
        localStorage.removeItem(user + "-" + id);
      } catch {}
      await refresh();
      if (!courses.some((c) => c.id === current)) await choose();
      else {
        if (task?.refs?.some((r) => r.course === id)) task = result = null;
        await show();
      }
      toast("课程已删除");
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
    case "teacher-focus":
      await api("catalog/focus/" + f.dataset.key, {
        ...data,
        page: +data.page,
        action: btn?.value || "save",
      });
      break;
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
      if (admin) {
        filter = data.kind;
        tab = "资料管理";
      }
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
    await action(b.dataset.do, b.dataset.id, b);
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
  if (id === "concept-select")
    $("#page").innerHTML = graphView(
      conceptData,
      value,
      !!conceptData.syllabus,
    );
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
    demoLogin = info.demoLogin === true;
    return api("me");
  })
  .then(enter)
  .catch((e) => {
    if (!$("#login")) {
      login();
      error(e);
    }
  });
