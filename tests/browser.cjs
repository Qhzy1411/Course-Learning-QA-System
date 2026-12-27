const { chromium } = require(
  require.resolve("playwright", {
    paths: [process.env.CODEX_MCP_NODE_PATH || process.cwd(), process.cwd()],
  }),
);
const assert = require("node:assert/strict");
(async () => {
  const browserEnv = Object.fromEntries(
    Object.entries(process.env).filter(([k]) => !k.startsWith("ATLAS_")),
  );
  const browser = await chromium.launch({
    channel: "chrome",
    headless: true,
    env: browserEnv,
  });
  const p = await browser.newPage({
    viewport: { width: 1440, height: 950 },
    locale: "zh-CN",
  });
  p.setDefaultTimeout(16000);
  const errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  const click = (s) => p.locator(s).first().click();
  const btn = (text) =>
    p.getByRole("button", { name: text, exact: true }).first().click();
  const shot = (name) => p.screenshot({ path: "local/" + name + ".png" });
  try {
    await p.goto(process.argv[2]);
    await p.waitForSelector("#login");
    const example = await p.evaluate(() => {
      const box = document.createElement("div");
      const source = "**第一份资料**";
      const items = [
        {
          kind: "选择",
          title:
            "以下哪份资料是这段引文的出处？「需求分析与描述内容（**多维度**）」",
          choices: [source],
          answer: source,
          page: 1,
        },
        {
          kind: "填空",
          title: "按原文补全关键内容。____与描述内容（**多维度**）",
          choices: [],
          answer: "**需求分析**",
          page: 1,
        },
      ];
      box.innerHTML = quizForm({ items });
      const prompts = box.textContent;
      const strong = box.querySelectorAll("label>span strong").length;
      const option = box.querySelectorAll("option")[1];
      const old = task;
      task = { refs: [{ page: 1 }] };
      box.innerHTML = quizResult({
        items,
        answers: [source, ""],
        grades: ["掌握", "跳过"],
      });
      task = old;
      const result = box.textContent;
      box.innerHTML = studyAnswer(
        "**关键概念** <img src=x> \`a**b**c\` 2**3**4",
      );
      return {
        prompts,
        strong,
        result,
        label: option.textContent,
        value: option.value,
        safe: !box.querySelector("img"),
        body: box.textContent,
      };
    });
    assert.equal(example.strong, 2);
    assert.equal(example.label, "第一份资料");
    assert.equal(example.value, "**第一份资料**");
    assert(!example.prompts.includes("**") && !example.result.includes("**"));
    assert(example.prompts.includes("____与描述内容（多维度）"));
    assert(
      example.safe &&
        example.body.includes("关键概念 <img src=x> a**b**c 2**3**4"),
    );
    const health = await p.request.get(new URL("/health", p.url()).href);
    const loginMode = await health.json();
    const needsKey = loginMode.protected && !loginMode.demoLogin;
    const preparePassword = async () => {
      if (loginMode.demoLogin) {
        assert.equal(await p.inputValue("#login [name=password]"), "123456");
        return;
      }
      const username = await p.inputValue("#login [name=user]");
      await p.fill(
        "#login [name=password]",
        process.env["ATLAS_" + username.toUpperCase() + "_PASSWORD"],
      );
    };
    const expectedPassword = loginMode.demoLogin ? "123456" : "";
    assert.equal(await p.inputValue("#login [name=user]"), "student");
    assert.equal(await p.inputValue("#login [name=password]"), expectedPassword);
    for (const [name, account] of [
      ["学生 B", "peer"],
      ["管理员", "admin"],
      ["学生 A", "student"],
    ]) {
      await btn(name);
      assert.equal(await p.inputValue("#login [name=user]"), account);
      assert.equal(await p.inputValue("#login [name=password]"), expectedPassword);
      assert.equal(await p.locator("#login [name=course_key]").count(), needsKey ? 1 : 0);
      if (needsKey) assert.equal(await p.inputValue("#login [name=course_key]"), "");
    }
    await shot("login");
    await preparePassword();
    if (needsKey)
      await p.fill("#login [name=course_key]", process.env.ATLAS_COURSE_KEY);
    await click("#login .primary");
    await p.waitForSelector("#ask");
    if (process.env.ATLAS_SHOWCASE === "1") {
      await p.waitForSelector(".home-review");
      await shot("demo-home");
      const terms = [
        [5, ["se", "cv", "fa", "cc"]],
        [4, ["os", "nt", "al", "ml", "as"]],
        [3, ["ds", "db", "cp"]],
      ];
      for (const [term, courses] of terms) {
        await p.selectOption("#term", String(term));
        for (const course of courses) {
          await click(`.nav [data-id="${course}"]`);
          await p.waitForSelector(`.nav .active[data-id="${course}"]`);
          await btn("知识图谱");
          const selector = course === "se" ? ".se-ch" : ".kg-node";
          await p.waitForSelector(selector);
          const nodes = p.locator(selector);
          assert.equal(await nodes.count(), course === "se" ? 8 : 10, course);
          const names = await nodes.evaluateAll((list) =>
            list.map((el) => el.getAttribute("aria-label") || el.textContent.trim()),
          );
          assert(names.every(Boolean) && new Set(names).size === names.length, course);
        }
      }
      console.log("12 course graph homepages passed");
      await p.selectOption("#term", "5");
      await click(".nav [data-id=cc]");
      await btn("知识图谱");
      await p.waitForSelector(".kg-node");
      assert.equal(await p.locator(".kg-node").count(), 10);
      await click('.kg-node[aria-label="虚拟化"]');
      await click(".kg-lesson [data-do=read]");
      await p.waitForSelector(".study-note[open]");
      await btn("关闭");
      await click(".nav [data-id=se]");
      await p.waitForSelector(".nav .active[data-id=se]");
      await btn("知识图谱");
      await p.waitForSelector(".se-ch");
      assert.equal(await p.locator(".se-ch").count(), 8);
      await shot("network");
      await click('.se-ch[data-se="6"]');
      await p.waitForSelector(".se-coverage");
      assert.equal(await p.locator(".se-point").count(), 52);
      assert.equal(await p.locator("#se-g0 .se-point").count(), 4);
      assert.equal(await p.locator("#se-g1 .se-point").count(), 6);
      assert.equal(await p.locator(".se-coverage [marker-end]").count(), 5);
      await shot("testing");
      if (process.argv[3] !== "public") {
        await click(".se-coverage [data-do=read]");
        await p.waitForFunction(
          () => document.querySelector("img.slide")?.naturalWidth > 950,
        );
        await btn("关闭");
      }
      await p.fill("#se-search", "判定覆盖");
      await click("#se-results button");
      await p.waitForSelector("#se-p1-1.se-hit");
      await p.fill("#se-search", "需求获取");
      await click("#se-results button");
      await p.waitForSelector("#se-p3-0.se-hit");
      await click('[data-se="0"]');
      await p.setViewportSize({ width: 390, height: 844 });
      await shot("network-mobile");
      assert(
        await p.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      await click('.se-ch[data-se="6"]');
      await shot("testing-mobile");
      assert(
        await p.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      await p.setViewportSize({ width: 1440, height: 950 });
      await btn("历史问答");
      await p.waitForSelector("button.title[data-do=task]");
      assert.equal(await p.locator("button.title[data-do=task]").count(), 4);
      // Replay one pending response, then poll the real saved task.
      await p.route("**/api/qa/task/*", async (route) => {
        const response = await route.fetch();
        const data = await response.json();
        await route.fulfill({ response, json: { ...data, state: "queued", answer: "" } });
      }, { times: 1 });
      await click("button.title[data-do=task]");
      await p.getByText(/回答已排队/).waitFor();
      await p.fill("#ask textarea", "下一个问题的草稿");
      assert.equal(await p.locator("#response [data-do=retry]").count(), 0);
      await p.waitForSelector("#quiz");
      assert.equal(await p.inputValue("#ask textarea"), "下一个问题的草稿");
      await btn("期末讲义");
      await p.waitForSelector("#chapters");
      await p.getByText("已提问 2 次", { exact: true }).first().waitFor();
      assert.equal(
        await p.locator("[data-do=pin],[data-do=to-review]").count(),
        0,
      );
      assert(!(await p.locator("#page").textContent()).includes("★ 复习要点"));
      const chapters = await p.locator(".guide-section h3").allTextContents();
      const expected =
        process.argv[3] === "public" ? [] : [1, 2, 3, 3, 4, 5, 6, 7, 8];
      const numbers = chapters
        .map((t) => t.match(/第 (\d+) 章/)?.[1])
        .filter(Boolean)
        .map(Number);
      assert.deepEqual(numbers, expected);
      assert.equal(
        await p.locator(".guide-section:not(:has(details))").count(),
        0,
      );
      if (process.argv[3] !== "public") {
        await p
          .locator(".guide-section")
          .filter({ hasText: "第 2 章" })
          .locator(".recall")
          .first()
          .locator("summary")
          .click();
      }
      await shot("revision");
      await p.setViewportSize({ width: 390, height: 844 });
      await shot("revision-mobile");
      assert(
        await p.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      await p.setViewportSize({ width: 1440, height: 950 });
      await btn("学习分析");
      await p.waitForSelector(".metrics");
      await shot("demo-insights");
      await btn("退出");
      await btn("管理员");
      if (process.argv[3]) {
        await preparePassword();
        if (needsKey)
          await p.fill(
            "#login [name=course_key]",
            process.env.ATLAS_COURSE_KEY,
          );
      }
      await click("#login .primary");
      await btn("资料管理");
      await p.waitForSelector(".material [data-do=focus]");
      const focus = p
        .locator(".material [data-do=focus]")
        .filter({ hasText: /^划重点$/ })
        .first();
      const docId = await focus.getAttribute("data-id");
      await focus.click();
      await p.fill(
        "#teacher-focus [name=prompt]",
        "示例资料的复习问题是什么？",
      );
      await p.fill("#teacher-focus [name=summary]", "测试管理员划定的重点。");
      await shot("teacher-focus");
      await btn("保存重点");
      const mark = p.locator('[data-do=focus][data-id="' + docId + '"]');
      await mark.filter({ hasText: "划重点 · 1" }).waitFor();
      await mark.click();
      await p.waitForSelector("#teacher-focus");
      assert.equal(
        await p.inputValue("#teacher-focus [name=summary]"),
        "测试管理员划定的重点。",
      );
      await btn("取消划重点");
      await mark.filter({ hasText: /^划重点$/ }).waitFor();
      await btn("班级分析");
      await p.waitForSelector(".class-bars");
      await p.getByText(/24 名学生/).waitFor();
      assert.equal(await p.locator(".teaching-card").count(), 3);
      await shot("demo-class");
      await btn("实际参与");
      await p.getByText("暂无达到展示人数的易错题").waitFor();
      await btn("演示班级");
      await click(".teaching-card [data-do=read]");
      await p.waitForSelector(".options");
      await btn("关闭");
      await p.setViewportSize({ width: 390, height: 844 });
      await shot("demo-class-mobile");
      assert(
        await p.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      await p.setViewportSize({ width: 1440, height: 950 });
      await btn("引用反馈");
      await p.getByText("待处理", { exact: true }).first().waitFor();
      assert.deepEqual(errors, []);
      console.log(
        "Demo student and teacher, graph, card, history, practice, feedback, live separation, desktop and mobile passed",
      );
      return;
    }
    await shot("home");
    // Created courses are isolated to this disposable test database.
    assert.equal(await p.locator(".remove-course").count(), 0);
    const addCourse = async (name, semester) => {
      await btn("添加课程");
      await p.selectOption("#add select", semester);
      await p.fill("#add [name=name]", name);
      await btn("添加到我的课程");
      await p.locator("main h1").filter({ hasText: name }).waitFor();
    };
    await addCourse("阅读实践", "5");
    const remove = p.getByRole("button", { name: "删除课程「阅读实践」" });
    await remove.click();
    await p
      .locator("#remove-course")
      .getByText(/大三上 · 阅读实践/)
      .waitFor();
    await shot("course-confirm");
    await btn("取消");
    assert(await remove.isVisible());
    await click(".nav [data-id=cc]");
    await p.waitForSelector(".nav [data-id=cc].active");
    await remove.click();
    await btn("确认删除");
    await remove.waitFor({ state: "detached" });
    assert.equal(await p.locator("main h1").textContent(), "云计算");
    await addCourse("阅读实践", "1");
    await p.setViewportSize({ width: 390, height: 844 });
    await remove.click();
    await btn("确认删除");
    await p.getByText("这个学期还没有课程").waitFor();
    await p.setViewportSize({ width: 1440, height: 950 });
    await p.selectOption("#term", "5");
    await p.waitForSelector("#ask");
    await p.waitForSelector("#toast", { state: "hidden" });
    console.log(
      "Delete course: cancel, confirm, keep current, empty term passed",
    );

    const checkManagement = async () => {
      await p.waitForSelector(".management");
      const addMaterial = async (name, kind, content, publish = true) => {
        await btn("上传版本");
        await p.fill("#upload [name=title]", name);
        await p.selectOption("#upload [name=kind]", kind);
        await p.fill("#upload [name=source]", "教学演示");
        await p.setInputFiles("#upload [name=file]", {
          name: "sample.txt",
          mimeType: "text/plain",
          buffer: Buffer.from(content),
        });
        await click("#upload button");
        await p.waitForSelector("dialog[open]", { state: "detached" });
        const row = p
          .locator('.management [data-kind="' + kind + '"] .material')
          .filter({ has: p.getByRole("heading", { name, exact: true }) });
        const preview = row.locator(".material-actions [data-do=read].outline");
        await preview.waitFor();
        if (publish) {
          await preview.click();
          await p.check("#auth");
          await click("#publish button");
          await p.waitForSelector("dialog[open]", { state: "detached" });
          await preview.waitFor({ state: "detached" });
        }
      };
      await addMaterial("云平台基础", "课件", "云平台按需分配计算资源。");
      await addMaterial("云平台基础", "课件", "云平台按需分配计算和存储资源。");
      await addMaterial("云平台基础", "作业", "请举例说明云服务的特点。");
      await addMaterial("资源管理", "课件", "资源分配与调度。");
      await addMaterial(
        "资源管理",
        "课件",
        "资源分配与调度的基本原则。",
        false,
      );
      await click(".management-toolbar [data-do=manage-kind]");
      const section = p.locator('.management [data-kind="课件"]');
      const material = section
        .locator(".material")
        .filter({ hasText: "云平台基础" });
      await material.getByText("当前 v2").waitFor();
      assert.equal(await section.locator("article").count(), 2);
      assert.equal(
        await p.locator('.management [data-kind="作业"] .material').count(),
        1,
      );
      assert(await section.getByText("v2 待发布", { exact: true }).isVisible());
      assert.equal(await p.locator(".versions:visible").count(), 0);
      await p.waitForSelector("#toast", { state: "hidden" });
      await shot("admin-materials");
      await material.locator("[data-do=versions]").click();
      assert.equal(await p.locator(".versions:visible").count(), 1);
      assert.deepEqual(
        await material.locator(".version-line strong").allTextContents(),
        ["v2", "v1"],
      );
      await shot("admin-records");
      await material
        .locator(".version-line")
        .last()
        .getByRole("button", { name: "撤回" })
        .click();
      await p.locator("#confirm").getByText("云平台基础 · v1").waitFor();
      await btn("关闭");
      await p.setViewportSize({ width: 390, height: 844 });
      assert(
        await p.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      await shot("admin-mobile");
      await p.locator('[data-do=manage-kind][data-id="作业"]').click();
      assert.equal(await p.locator(".management section").count(), 1);
      await p
        .locator('.management [data-kind="作业"]')
        .getByText("当前 v1")
        .waitFor();
      await p.setViewportSize({ width: 1440, height: 950 });
      console.log(
        "Admin: categories, current, pending, per-file history and mobile layout passed",
      );
    };
    if (process.argv[3] === "public") {
      await p.selectOption("#term", "3");
      await p.waitForSelector(".nav [data-id=ds]");
      await btn("期末讲义");
      if (process.env.CHECK_COACH === "1") {
        // The model check has already asked a question as this student.
        await p
          .locator(".guide-question")
          .filter({ hasText: "队列" })
          .first()
          .waitFor();
      } else {
        await p.getByText("本课还没有复习内容").waitFor();
      }
      await shot("public-guide");
      await btn("课程资料");
      await click(".filters [data-id=公开习题]");
      await click(".item .title");
      await btn("查看参考答案");
      await p.waitForSelector("#solution .study-answer");
      await btn("下一题");
      assert.equal(await p.locator("#solution").textContent(), "");
      await btn("关闭");
      await btn("学习首页");
      await p.fill("#ask textarea", "队列有什么特点？");
      await btn("只查原文");
      await p.waitForSelector("#response [data-do=read]");
      await shot("public-search");
      await click("#response [data-do=read]");
      await p.waitForSelector(".chapter .focus");
      await btn("关闭");
      await btn("退出");
      await p.waitForSelector("#login");
      assert.deepEqual(errors, []);
      await btn("管理员");
      await preparePassword();
      await click("#login .primary");
      await checkManagement();
      assert.deepEqual(errors, []);
      console.log("Public seed browser flow passed");
      return;
    }
    const fullPage = async () => {
      await p.waitForFunction(
        () => document.querySelector("img.slide")?.naturalWidth > 950,
      );
    };
    await btn("课程资料");
    await btn("云计算服务模式");
    await fullPage();
    await p.keyboard.press("ArrowRight");
    await fullPage();
    await p.waitForFunction(() =>
      Array.from(document.querySelectorAll(".mini img[src]")).some(
        (i) => i.naturalWidth > 60,
      ),
    );
    await shot("slides");
    await p.setViewportSize({ width: 390, height: 844 });
    await shot("reader-mobile");
    assert(
      await p.evaluate(
        () => document.querySelector(".controls").scrollWidth <= innerWidth,
      ),
    );
    await p.setViewportSize({ width: 1440, height: 950 });
    await btn("放大");
    assert(await p.locator("#display.zoom1").count());
    await p.selectOption("#locations", "4");
    await btn("关闭");
    const chapterOrder = async (courseId, expected) => {
      const count = expected.length;
      await click("[data-id=" + courseId + "]");
      await p.waitForSelector(".nav .active[data-id=" + courseId + "]");
      await btn("课程资料");
      await click(".filters [data-id=课件]");
      await p.waitForFunction(
        (n) => document.querySelectorAll(".item .title").length === n,
        count,
      );

      const numbers = (labels) =>
        labels.map((x) => Number(x.match(/第\s*(\d+)\s*章/)[1]));
      assert.deepEqual(
        numbers(await p.locator(".item .title").allTextContents()),
        expected,
      );
      await click(".tabs [data-id=期末讲义]");
      await p.getByText("本课还没有复习内容").waitFor();
      assert.equal(await p.locator(".guide-section").count(), 0);
    };
    await chapterOrder("fa", [1, 2, 3]);
    await click("[data-id=cv]");
    await p.waitForSelector(".nav .active[data-id=cv]");
    await btn("课程资料");
    await click(".filters [data-id=课件]");
    await p.waitForSelector(".filters .active[data-id=课件]");
    await p.waitForSelector('.item .title:text-is("傅里叶变换")');
    assert.deepEqual(await p.locator(".item .title").allTextContents(), [
      "图像基本运算",
      "傅里叶变换",
      "频率域图像增强",
    ]);
    await shot("cv-list");
    await btn("傅里叶变换");
    await fullPage();
    assert.equal(await p.locator("#locations option").count(), 55);
    await p.selectOption("#locations", "19");
    await fullPage();
    await shot("cv-slide");
    await btn("关闭");
    await btn("频率域图像增强");
    await fullPage();
    assert.equal(await p.locator("#locations option").count(), 91);
    assert.deepEqual(
      (await p.locator("#locations option").allTextContents()).slice(0, 4),
      ["幻灯片 1", "幻灯片 2", "幻灯片 3", "幻灯片 4"],
    );
    await btn("关闭");
    await p.selectOption("#term", "3");
    await chapterOrder("cp", [1, 3, 4]);
    await p.selectOption("#term", "5");
    await click("[data-id=se]");
    await p.waitForSelector(".nav .active[data-id=se]");
    await btn("课程资料");
    console.log(
      "Reading order OK: FA 1–3, CP 1/3/4; CV 3 files with original slide previews",
    );
    await btn("软件测试");
    await fullPage();
    await shot("pdf");
    await btn("关闭");
    await click(".filters [data-id=作业]");
    await btn("软件需求 · 课堂作业");
    await p.waitForSelector(".options");
    assert.equal(await p.locator("#jump-task option").count(), 39);
    assert.equal(await p.locator("#solution").textContent(), "");
    await click(".options label:last-child");
    await shot("work");
    await btn("查看参考答案");
    await p.locator("#solution").getByText("回答正确").waitFor();
    await p.locator("#solution").getByText("简要讲解").waitFor();
    await shot("solution");
    await btn("下一题");
    assert.equal(await p.locator("#solution").textContent(), "");
    await btn("上一题");
    assert(await p.locator("input[value=D]").isChecked());
    await p.selectOption("#jump-task", "20");
    assert.equal(await p.locator(".options label").count(), 2);
    await click(".options label:first-child");
    await btn("查看参考答案");
    await p.locator("#solution").getByText("你选了 A").waitFor();
    await p.selectOption("#jump-task", "38");
    await p.fill("#question textarea", "写下约束条件。");
    await btn("查看参考答案");
    await p.waitForSelector("#solution .study-answer");
    assert((await p.locator("#solution .study-answer p").count()) >= 2);
    await p.setViewportSize({ width: 390, height: 844 });
    await p.selectOption("#jump-task", "0");
    await btn("查看参考答案");
    await p.waitForSelector("#solution .key");
    assert(
      await p.evaluate(
        () => document.querySelector(".sheet-scroll").scrollWidth <= innerWidth,
      ),
    );
    await shot("task-mobile");
    await p.setViewportSize({ width: 1440, height: 950 });
    await btn("关闭");
    await btn("软件需求 · 课堂作业");
    await p.waitForSelector(".options");
    assert.equal(await p.locator(".options input:checked").count(), 0);
    console.log(
      "Homework: 39 questions, single, judgment, written, reveal, navigation, reset and 390px layout OK",
    );
    await click(".options label:first-child");
    await btn("查看参考答案");
    await p
      .locator("#solution")
      .getByText(/已记录 · 需巩固/)
      .waitFor();
    await btn("关闭");
    await btn("学习分析");
    await p.waitForSelector(".review-card");
    await btn("AI 复习建议");
    await p
      .locator("#coach-result")
      .getByText(/本机 AI|复习提示/)
      .waitFor({ timeout: 30000 });
    if (process.env.CHECK_COACH) {
      assert.match(
        await p.locator("#coach-result").textContent(),
        /本机 AI[\s\S]+迁移练习/,
      );
    }
    await shot("learning");
    console.log(
      "Coach",
      (await p.locator("#coach-result").textContent()).slice(0, 5),
    );
    await btn("自愿加入");
    await btn("退出统计");
    await p.waitForSelector("[data-do=participate][data-id=on]");
    await btn("期末讲义");
    await p.waitForSelector("#chapters");
    const wrong = p.locator(".guide-mistake").filter({ hasText: "核心要素" });
    await wrong.locator("summary").click();
    await wrong.getByRole("button", { name: "重新作答" }).click();
    assert.equal(await p.inputValue("#jump-task"), "0");
    await click(".options label:last-child");
    await btn("查看参考答案");
    await p
      .locator("#solution")
      .getByText(/已记录 · 正确/)
      .waitFor();
    await btn("关闭");
    await p
      .getByText(/1 题已订正/)
      .first()
      .waitFor();
    await btn("知识图谱");
    await click('.se-ch[data-se="6"]');
    await p.waitForSelector(".se-coverage");
    await shot("concepts");
    await p.setViewportSize({ width: 390, height: 844 });
    assert(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    await p.setViewportSize({ width: 1440, height: 950 });
    await click("#page [data-do=read]");
    await fullPage();
    console.log(
      "Learning insights, consent, retry, correction, graph and source OK",
    );
    await btn("关闭");
    await p.selectOption("#term", "3");
    await btn("课程资料");
    await click(".filters [data-id=电子教材]");
    await click(".item .title");
    await p.waitForSelector(".chapter");
    await shot("chapter");
    await btn("关闭");
    await p.selectOption("#term", "5");
    await p.waitForSelector("#ask");
    await p.setViewportSize({ width: 390, height: 844 });
    await shot("mobile");
    assert(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    await p.setViewportSize({ width: 1440, height: 950 });
    await click("[data-do=example]");
    await click("#ask .primary");
    await p.waitForSelector("#quiz");
    await click(".evidence summary");
    await p.waitForSelector(".evidence [data-do=source]");
    await shot("answer");
    await click("[data-do=read]");
    await p.waitForSelector("dialog[open] .reader .focus");
    await fullPage();
    assert(
      (await p.locator("#locations option:checked").textContent()).includes(
        "116",
      ),
    );
    await click("[data-reader=dismiss]");
    await click("[data-do=feedback]");
    await p.fill("[name=comment]", "示例反馈");
    await click("#confirm button");
    await p.waitForSelector("dialog[open]", { state: "detached" });
    assert.equal(await p.locator("[data-do=pin]").count(), 0);
    await p.selectOption("#quiz select", { index: 1 });
    await p.fill("[name=a2]", "示例作答");
    await click("#quiz button");
    await click("[data-do=grade]");
    await p.getByText("已同步到期末讲义").waitFor();
    await click(".tabs [data-id=期末讲义]");
    await p.waitForSelector(".guide-question");
    await click(".guide-question summary");
    await p.waitForSelector(".guide-question .study-answer");
    await shot("guide");
    assert(
      (
        await p.locator(".guide-question .study-answer").first().textContent()
      ).startsWith("答："),
    );
    assert(!(await p.locator("#page").textContent()).includes("★ 复习要点"));
    await btn("历史问答");
    await p.waitForSelector('button.title[data-do="task"]');
    // --model may already have asked the same question in this temporary session.
    const previous = await p.locator('button.title[data-do="task"]').count();
    await btn("学习首页");
    await btn("收起结果");
    await p.fill(
      "#ask textarea",
      "请问容器编排和操作系统的资源调度有什么联系？",
    );
    await click("#ask .primary");
    await p.waitForSelector("#quiz");
    await btn("期末讲义");
    const grouped = p.locator(".guide-question");
    await grouped
      .getByText(`已提问 ${previous + 1} 次`, { exact: true })
      .waitFor();
    assert.equal(await grouped.count(), 1);
    await grouped.locator("summary").click();
    await grouped.getByText(/最近自测/).waitFor();
    assert(!(await grouped.locator("summary").textContent()).includes("请问"));
    await btn("历史问答");
    await p.waitForSelector('button.title[data-do="task"]');
    assert.equal(
      await p.locator('button.title[data-do="task"]').count(),
      previous + 1,
    );
    console.log(
      `Guide: ${previous + 1} questions, 1 entry, latest quiz and all history rows passed`,
    );
    await btn("课程资料");
    await btn("写笔记");
    await p.fill("[name=title]", "隔离测试");
    await p.fill("[name=note]", "只用于测试个人资料权限。");
    await click("#upload button");
    await click("[data-do=remove]");
    await click("#confirm button");
    await p.getByText("暂无这类资料").waitFor();
    await p.selectOption("#term", "4");
    await p.waitForSelector("[data-id=os]");
    assert.equal(await p.locator(".nav button").count(), 5);
    await btn("退出");
    await btn("学生 B");
    await preparePassword();
    if (needsKey)
      await p.fill("#login [name=course_key]", process.env.ATLAS_COURSE_KEY);
    await click("#login .primary");
    await btn("课程资料");
    await btn("云计算服务模式");
    await fullPage();
    await btn("关闭");
    await btn("历史问答");
    await p.getByText("还没有问答记录").waitFor();
    await btn("期末讲义");
    await p.getByText(/0 条问答/).waitFor();
    await btn("退出");
    await btn("管理员");
    await preparePassword();
    if (needsKey)
      await p.fill("#login [name=course_key]", process.env.ATLAS_COURSE_KEY);
    await click("#login .primary");
    await btn("引用反馈");
    await click("[data-do=resolve]");
    await p.fill("[name=reply]", "已对照原文核实");
    await click("#confirm button");
    await p.getByText(/处理意见.*已对照/).waitFor();
    await btn("资料管理");
    await btn("上传版本");
    await p.fill("[name=title]", "独立测试课件");
    await p.fill("[name=source]", "本地测试");
    await p.setInputFiles("[name=file]", {
      name: "fixture.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("临时课件，仅测试发布。"),
    });
    await click("#upload button");
    await btn("预览与发布");
    await p.check("#auth");
    await click("#publish button");
    await p.waitForSelector("dialog[open]", { state: "detached" });
    await p
      .locator(".material")
      .filter({ hasText: "独立测试课件" })
      .getByText("当前 v1")
      .waitFor();
    assert.deepEqual(errors, []);
    await btn("班级分析");
    await p.getByText("暂无达到展示人数的易错题").waitFor();
    await btn("知识图谱");
    await p.waitForSelector("#concept-select");
    assert.deepEqual(errors, []);
    console.log("Browser flow passed");
  } catch (e) {
    await shot("failure");
    console.log(errors, await p.locator("#toast").textContent());
    throw e;
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
