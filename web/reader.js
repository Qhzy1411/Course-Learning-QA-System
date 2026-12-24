"use strict";
// Keep the original page id as the stable address across citations, search and reading.
let turn = 0,
  magnification = 0,
  transcript = false,
  watching,
  previewTimer;
const graphics = {
  back: "M15 5l-7 7 7 7",
  forward: "M9 5l7 7-7 7",
  smaller: "M5 12h14",
  bigger: "M5 12h14M12 5v14",
  outline: "M3 4h18v16H3zM9 4v16M5.8 8h.3m-.3 4h.3m-.3 4h.3",
  expand: "M4 9V4h5m6 0h5v5M4 15v5h5m6 0h5v-5",
  minimize: "M9 4v5H4m16 0h-5V4M4 15h5v5m6 0v-5h5",
};
Object.assign(icons, graphics);
const command = (a, title, text) =>
  `<button type="button" data-reader="${a}" aria-label="${title}" title="${title}">${text || icon(a)}</button>`;
const pageUrl = (p, size) => `/api/catalog/page/${reading.id}/${p.id}/${size}`;
function publication(d) {
  if (!admin || d.state !== "ready") return "";
  const current = managed.find((m) => m.id === d.id);
  return `<form id="publish" data-key="${d.id}" data-current="${current?.current || ""}"><label><input id="auth" required type="checkbox"/>已核对原文、定位及授权，同意发布给本课学生${current?.current ? "并替换原版本" : ""}</label><button class="primary">确认发布 v${d.ver}</button></form>`;
}
function headerFor(d) {
  const name = courses.find((c) => c.id === d.course)?.name;
  return `<div class="bookbar"><div class="booktitle"><div class="filebadge">${icon(["ppt", "pptx"].includes(d.ext) ? "slides" : d.kind === "笔记" ? "note" : "book")}</div><div><h2>${esc(d.title)}</h2><small>${esc(name)} · ${kindLabel(d.kind)} · v${d.ver} · ${d.owner ? "仅自己可见" : d.state === "ready" ? "发布预览" : "本课共享"}</small></div></div><div class="bookbuttons">${command("expand", "放大窗口")}${command("dismiss", "关闭", icon("close"))}</div></div>`;
}
function openBook(d, contents, isSlides) {
  dialog.className = "book-dialog " + (isSlides ? "deck" : "paper");
  dialog.innerHTML =
    headerFor(d) +
    `<div id="err" class="error"></div>` +
    publication(d) +
    contents;
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}
function paragraphs(pages, kind, page) {
  let inCode = false;
  const question = ["作业", "公开习题"].includes(kind);
  return pages
    .map((p, i) => {
      let value = p.body,
        block = "";
      if (question) {
        const parts = value.split(/\n(?=[A-H][.、．]\s*)/);
        block = `<div class="question-head"><span>${esc(p.loc)}</span>${parts.length > 1 ? "选择题" : "思考题"}</div><p class="stem">${markup(parts[0])}</p>`;
        if (parts.length > 1)
          block += `<div class="options">${parts
            .slice(1)
            .map(
              (line) =>
                `<div><b>${esc(line[0])}</b><span>${markup(line.slice(2).trim())}</span></div>`,
            )
            .join("")}</div>`;
      } else if (/^\x60{3}/.test(value)) {
        inCode = !inCode;
        block = "";
      } else if (inCode) block = `<pre>${esc(value)}</pre>`;
      else if (/^#{1,6}\s/.test(value))
        block = `<h3>${markup(value.replace(/^#+\s*/, ""))}</h3>`;
      else if (/^[-*+]\s/.test(value))
        block = `<p class="point">${markup(value.slice(2))}</p>`;
      else if (/^>\s/.test(value))
        block = `<blockquote>${markup(value.slice(2))}</blockquote>`;
      else block = `<p>${markup(value)}</p>`;
      return `<section id="p${p.id}" data-loc="${p.id}" class="passage ${question ? "problem" : ""} ${page == p.id ? "focus" : ""}">${block}</section>`;
    })
    .join("");
}
function sourceNote(d) {
  const source = d.source || "";
  if (!source) return "";
  return `<details class="source-note"><summary>资料来源</summary><p>${esc(source)}</p></details>`;
}
function showPaper(d, page) {
  const mode =
    d.kind === "电子教材" ? "chapter" : d.kind === "笔记" ? "notebook" : "work";
  const label = d.kind === "电子教材" ? "教材节选" : kindLabel(d.kind);
  const note = d.rendering
    ? "正在生成原版预览，完成后会自动显示。"
    : ["ppt", "pptx", "pdf"].includes(d.ext)
      ? "当前仅有文字。原版预览不可用，请尝试导入文本型 PDF。"
      : "";
  openBook(
    d,
    `<div class="sheet-scroll reader"><article class="sheet ${mode}">${note ? `<p class="notice">${note}</p>` : ""}<div class="edition">${esc(label)}${d.kind === "电子教材" ? "　" + esc(d.pages[0].loc.split("·")[0]) : ""}</div><h1>${esc(d.title)}</h1>${paragraphs(d.pages, d.kind, page)}${sourceNote(d)}</article></div>`,
    false,
  );
  if (page) $("#p" + page)?.scrollIntoView({ block: "center" });
  if (!admin) {
    bookmark(page || d.pages[0].id);
    const scroll = $(".sheet-scroll");
    scroll.addEventListener(
      "scroll",
      () => {
        const y = scroll.getBoundingClientRect().top + 70;
        const focus = [...scroll.querySelectorAll("[data-loc]")].find(
          (e) => e.getBoundingClientRect().bottom > y,
        );
        if (focus && reading === d) bookmark(focus.dataset.loc);
      },
      { passive: true },
    );
  }
}
function showDeck(d, page) {
  turn = Math.max(
    0,
    d.pages.findIndex((p) => p.id == page),
  );
  magnification = 0;
  transcript = false;
  openBook(
    d,
    `<div class="reader desk">
 <nav class="film" aria-label="页面缩略图"><div class="film-label">${d.ext.toUpperCase()} · ${d.pages.length} 页</div>
 ${d.pages.map((p, i) => `<button type="button" class="mini" data-index="${i}" aria-label="跳转到${esc(p.loc)}"><span>${esc(p.loc.replace(/\D/g, ""))}</span>${p.visual ? `<img decoding="async" data-src="${pageUrl(p, "thumb")}" alt="">` : "文字"}</button>`).join("")}</nav>
 <div class="viewport"><div id="display"></div>
 <div class="controls"><div>${command("outline", "目录")}${command("text", "切换原版和文字", "文字")}</div>
 <div>${command("back", "上一页")}<select id="locations" aria-label="跳转原页">${d.pages.map((p, i) => `<option value="${i}">${esc(p.loc)}</option>`).join("")}</select>${command("forward", "下一页")}</div>
 <div>${command("smaller", "缩小")}${command("reset", "适应窗口", "适应")}${command("bigger", "放大")}</div></div></div></div>`,
    true,
  );
  watching?.disconnect();
  watching = new IntersectionObserver(
    (entries) => {
      for (const e of entries)
        if (e.isIntersecting) {
          const img = e.target;
          img.src = img.dataset.src;
          watching.unobserve(img);
        }
    },
    { root: $(".film"), rootMargin: "220px" },
  );
  for (const img of dialog.querySelectorAll(".mini img")) watching.observe(img);
  flip(turn);
}
function zoom(level) {
  magnification = Math.min(5, Math.max(0, level));
  const canvas = $("#display");
  if (!canvas) return;
  canvas.className = "zoom" + magnification;
  const reset = $("[data-reader=reset]");
  reset.textContent = magnification
    ? ["", "125%", "150%", "175%", "200%", "250%"][magnification]
    : "适应";
  $("[data-reader=smaller]").disabled = magnification === 0;
  $("[data-reader=bigger]").disabled = magnification === 5;
}
function flip(index) {
  if (!reading || !$("#display") || index < 0 || index >= reading.pages.length)
    return;
  turn = index;
  const p = reading.pages[turn];
  const canvas = $("#display");
  const previous = $(".mini.selected");
  if (previous) previous.classList.remove("selected");
  const selected = $('.mini[data-index="' + turn + '"]');
  selected.classList.add("selected");
  selected.scrollIntoView({ block: "nearest" });
  $("#locations").value = turn;
  $("[data-reader=back]").disabled = turn === 0;
  $("[data-reader=forward]").disabled = turn === reading.pages.length - 1;
  $("[data-reader=text]").textContent = transcript ? "原版" : "文字";
  if (transcript || !p.visual) {
    canvas.innerHTML = `<article class="sheet focus"><div class="edition">${esc(p.loc)} · ${p.visual ? "页内文字" : "文字预览"}</div><p>${markup(p.body) || "本页为图片，请切换到原版。"}</p></article>`;
  } else {
    canvas.innerHTML = `<div class="slide-frame"><img class="slide focus" alt="${esc(p.loc)}" draggable="false"></div>`;
    const img = $(".slide");
    img.onerror = () => {
      if (img.isConnected)
        canvas.innerHTML =
          '<div class="empty">页面暂时无法读取，请关闭后重新打开资料。</div>';
    };
    img.src = pageUrl(p, "full");
  }
  canvas.scrollTo(0, 0);
  zoom(magnification);
  if (!admin) bookmark(p.id);
}
function showExercises(d, page) {
  const pages = d.pages,
    drafts = new Map(),
    attempts = new Map();
  openBook(
    d,
    `<div class="sheet-scroll reader"><article class="sheet exercises">
 <div class="exercise-nav"><select id="jump-task" aria-label="选择题号">${pages.map((q, i) => `<option value="${i}">第 ${i + 1} 题 / 共 ${pages.length} 题</option>`).join("")}</select>
 <div><button type="button" id="prev-task">上一题</button><button type="button" class="outline" id="next-task">下一题</button></div></div>
 <div id="question"></div><small class="draft-note">草稿关闭即清空。选择题查看答案后记录判定结果，文字题由本人自评。</small>${sourceNote(d)}</article></div>`,
    false,
  );
  const jump = $("#jump-task"),
    prev = $("#prev-task"),
    next = $("#next-task"),
    frame = $("#question");
  function go(index) {
    const p = pages[index];
    jump.value = index;
    prev.disabled = index === 0;
    next.disabled = index === pages.length - 1;
    const [stem, ...choices] = p.body.split(/\n(?=[A-H][.、．]\s*)/);
    const selected = drafts.get(p.id) || "";
    frame.innerHTML = `<div class="question-head"><span>${esc(p.problem)}</span><small id="answered"></small></div>
   ${d.source === "知行 · 自编概念与应用练习" && p.concept_note ? `<details class="study-note" ${page == p.id ? "open" : ""}><summary>知识点讲解</summary><p>${markup(p.concept_note)}</p></details>` : ""}
   <p class="stem" id="stem">${markup(stem)}</p>
   ${
     choices.length
       ? `<div class="options" role="radiogroup" aria-labelledby="stem">${choices.map((x) => `<label><input type="radio" name="option" value="${x[0]}" ${selected === x[0] ? "checked" : ""}><b>${x[0]}</b><span>${markup(x.slice(2).trim())}</span></label>`).join("")}</div>`
       : `<textarea aria-label="我的作答" maxlength="6000" rows="5" placeholder="在这里写下你的思路，再对照参考答案。">${esc(selected)}</textarea>`
   }
   <div class="task-actions"><button type="button" class="primary" id="reveal" aria-expanded="false" aria-controls="solution">查看参考答案</button><button type="button" id="clear-task">清空作答</button></div>
   <div id="solution" aria-live="polite" hidden></div>`;
    const result = $("#solution"),
      reveal = $("#reveal"),
      clear = $("#clear-task");
    function progress() {
      $("#answered").textContent = `已作答 ${drafts.size} / ${pages.length}`;
      clear.disabled = !drafts.has(p.id);
      jump.options[index].textContent =
        `第 ${index + 1} 题 / 共 ${pages.length} 题${drafts.has(p.id) ? "　✓" : ""}`;
    }
    function hide() {
      result.hidden = true;
      result.textContent = "";
      reveal.textContent = "查看参考答案";
      reveal.setAttribute("aria-expanded", "false");
    }
    frame.oninput = (e) => {
      attempts.delete(p.id);
      if (e.target.value.trim()) drafts.set(p.id, e.target.value);
      else drafts.delete(p.id);
      progress();
      hide();
    };
    clear.onclick = () => {
      drafts.delete(p.id);
      attempts.delete(p.id);
      go(index);
    };
    reveal.onclick = async () => {
      if (!result.hidden) {
        hide();
        return;
      }
      reveal.disabled = true;
      try {
        const s = await api(`catalog/solution/${d.id}/${p.id}`);
        if (!result.isConnected || reading !== d) return;
        const choice = choices.find((x) => x[0] === s.answer);
        const value = drafts.get(p.id);
        const feedback =
          value && choice
            ? value === s.answer
              ? "回答正确"
              : `你选了 ${esc(value)}`
            : "";
        result.innerHTML = `<div class="spread"><strong>参考答案</strong><small>${feedback}</small></div>
       ${choice ? `<p class="key">${markup(choice)}</p>` : studyAnswer(s.answer)}
       <strong>简要讲解</strong><p>${markup(s.explanation)}</p>`;
        if (!admin && value && !d.owner) {
          const marker = document.createElement("div");
          marker.className = "row wrap";
          result.append(marker);
          if (!attempts.has(p.id))
            attempts.set(p.id, { key: crypto.randomUUID() });
          const trial = attempts.get(p.id);
          const record = async (grade) => {
            if (trial.sending) return;
            trial.sending = true;
            try {
              const status = await api(
                "study/work/" + d.course + "/" + d.id + "/" + p.id,
                { key: trial.key, ...(choice ? { choice: value } : { grade }) },
              );
              trial.saved = status.outcome;
              marker.textContent =
                "已记录 · " + trial.saved + "　可在学习分析中查看";
            } catch (err) {
              marker.textContent = "记录失败 · " + err.message;
            } finally {
              trial.sending = false;
            }
          };
          if (trial.saved) marker.textContent = "已记录 · " + trial.saved;
          else if (choice) await record();
          else
            for (const grade of ["需巩固", "已掌握"]) {
              const b = document.createElement("button");
              b.type = "button";
              b.className = "outline";
              b.textContent = "自评 · " + grade;
              b.onclick = () => record(grade);
              marker.append(b);
            }
        }
        if (!result.isConnected || reading !== d || drafts.get(p.id) !== value)
          return;
        result.hidden = false;
        reveal.textContent = "收起参考答案";
        reveal.setAttribute("aria-expanded", "true");
        result.scrollIntoView({ block: "nearest" });
      } catch (e) {
        if (result.isConnected) error(e);
      } finally {
        reveal.disabled = false;
      }
    };
    progress();
    $(".sheet-scroll").scrollTop = 0;
    if (!admin) bookmark(p.id);
  }
  prev.onclick = () => go(jump.selectedIndex - 1);
  next.onclick = () => go(jump.selectedIndex + 1);
  jump.onchange = () => go(jump.selectedIndex);
  go(
    Math.max(
      0,
      pages.findIndex((p) => p.id == page),
    ),
  );
}
async function read(s) {
  const [key, page] = s.split(":");
  const who = user,
    stamp = epoch;
  const d = await api("catalog/read/" + key);
  if (who !== user || stamp !== epoch) return;
  reading = d;
  if (d.pages.length && d.pages.every((p) => p.problem)) showExercises(d, page);
  else if (d.pages.some((p) => p.visual) && !d.rendering) showDeck(d, page);
  else showPaper(d, page);
  if (d.rendering) {
    previewTimer = setTimeout(() => {
      if (dialog.open && reading === d)
        read(key + ":" + (page || "")).catch(error);
    }, 2200);
  }
}
dialog.addEventListener("click", (e) => {
  const thumb = e.target.closest(".mini");
  if (thumb) {
    flip(+thumb.dataset.index);
    if (innerWidth < 740) dialog.classList.remove("toggle-nav");
    return;
  }
  const op = e.target.closest("[data-reader]")?.dataset.reader;
  switch (op) {
    case "dismiss":
      dialog.close();
      break;
    case "back":
      flip(turn - 1);
      break;
    case "forward":
      flip(turn + 1);
      break;
    case "bigger":
      zoom(magnification + 1);
      break;
    case "smaller":
      zoom(magnification - 1);
      break;
    case "reset":
      zoom(0);
      break;
    case "outline":
      dialog.classList.toggle("toggle-nav");
      $(".mini.selected")?.scrollIntoView({ block: "nearest" });
      break;
    case "text":
      transcript = !transcript;
      flip(turn);
      break;
    case "expand": {
      const large = dialog.classList.toggle("expanded");
      const btn = $("[data-reader=expand]");
      btn.innerHTML = icon(large ? "minimize" : "expand");
      btn.title = large ? "还原窗口" : "放大窗口";
      btn.setAttribute("aria-label", btn.title);
      break;
    }
  }
});
dialog.addEventListener("change", (e) => {
  if (e.target.id === "locations") flip(Number(e.target.value));
});
dialog.addEventListener("keydown", (e) => {
  if (!$("#display") || e.target.matches("select,input,textarea")) return;
  if (
    ["ArrowLeft", "ArrowRight", "PageUp", "PageDown", "Home", "End"].includes(
      e.key,
    )
  ) {
    e.preventDefault();
    flip(
      e.key === "Home"
        ? 0
        : e.key === "End"
          ? reading.pages.length - 1
          : turn + (["ArrowLeft", "PageUp"].includes(e.key) ? -1 : 1),
    );
  }
});
dialog.addEventListener("close", () => {
  if (dialog.open) return;
  clearTimeout(previewTimer);
  watching?.disconnect();
  if (dialog.classList.contains("book-dialog")) {
    dialog.innerHTML = "";
    reading = null;
    if (user && course && !admin && ["期末讲义", "学习分析"].includes(tab))
      show().catch(error);
    if (user && course && !admin && ["课程资料", "学习首页"].includes(tab)) {
      const frame = $("#page");
      const last = $("#page .resume");
      if (last) last.remove();
      if (frame && !task) frame.insertAdjacentHTML("beforeend", resumeLink());
    }
  }
});
