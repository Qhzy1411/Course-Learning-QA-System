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
    await shot("login");
    await p.fill(
      "#login [name=password]",
      process.env[
        "ATLAS_" +
          (await p.inputValue("#login [name=user]")).toUpperCase() +
          "_PASSWORD"
      ],
    );
    if (process.argv[3] === "full")
      await p.fill("#login [name=course_key]", process.env.ATLAS_COURSE_KEY);
    await click("#login .primary");
    await p.waitForSelector("#ask");
    await shot("home");
    if (process.argv[3] === "public") {
      await p.selectOption("#term", "3");
      await p.waitForSelector(".nav [data-id=ds]");
      await btn("期末讲义");
      await p.waitForSelector(".recall .study-answer");
      assert(
        (
          await p.locator(".recall .study-answer").first().textContent()
        ).startsWith("答："),
      );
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
      await p.waitForSelector("#chapters");
      assert.deepEqual(
        numbers(
          (await p.locator("#chapters option").allTextContents()).slice(1),
        ),
        expected,
      );
    };
    await chapterOrder("fa", [1, 2, 3]);
    await click("[data-id=cv]");
    await p.waitForSelector(".nav .active[data-id=cv]");
    await btn("课程资料");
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
    await chapterOrder("ja", [1, 2, 3]);
    await chapterOrder("cp", [1, 4]);
    await p.selectOption("#term", "5");
    await click("[data-id=se]");
    await p.waitForSelector(".nav .active[data-id=se]");
    await btn("课程资料");
    console.log(
      "Reading order OK: FA 1–3, Java 1–3, CP 1/4; CV 3 files with original slide previews",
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
    await click("[data-do=pin]");
    await btn("取消复习标记");
    await btn("标为复习要点");
    await p.getByText("取消复习标记").waitFor();
    await p.selectOption("#quiz select", { index: 1 });
    await p.fill("[name=a2]", "示例作答");
    await click("#quiz button");
    await click("[data-do=grade]");
    await p.getByText("已同步到期末讲义").waitFor();
    await click(".tabs [data-id=期末讲义]");
    await p.getByText("★ 复习要点").waitFor();
    const concept = p
      .locator("details.recall")
      .filter({ hasText: "IaaS、PaaS 和 SaaS 有什么区别" });
    await concept.waitFor();
    assert(
      (await concept.locator(".study-answer").textContent()).startsWith("答："),
    );
    assert.equal(await concept.locator(".study-answer p").count(), 4);
    await concept.scrollIntoViewIfNeeded();
    await shot("guide");
    await concept.locator("button").click();
    await fullPage();
    assert(
      (await p.locator("#locations option:checked").textContent()).endsWith(
        " 3",
      ),
    );
    await btn("关闭");
    console.log("Guide: cloud models, four paragraphs, link to slide 3 OK");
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
    assert.equal(await p.locator(".nav button").count(), 8);
    await btn("退出");
    await btn("学生 B");
    await p.fill(
      "#login [name=password]",
      process.env[
        "ATLAS_" +
          (await p.inputValue("#login [name=user]")).toUpperCase() +
          "_PASSWORD"
      ],
    );
    if (process.argv[3] === "full")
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
    await p.fill(
      "#login [name=password]",
      process.env[
        "ATLAS_" +
          (await p.inputValue("#login [name=user]")).toUpperCase() +
          "_PASSWORD"
      ],
    );
    if (process.argv[3] === "full")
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
    await p.getByText(/独立测试课件.*v1/).waitFor();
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
