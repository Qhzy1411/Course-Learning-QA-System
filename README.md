# 知行 · 面向课程学习的智能问答与知识检索系统

系统 v2.5 ｜ 部署说明 v2.9 ｜ Windows · Python 3.12 x64

学生可以跨学期查找原文、核对回答的引用、完成自测并整理个人复习讲义。课程管理员负责资料预览、发布、停用、撤回和引用反馈。网关、课程资料与检索、问答、学习记录、模型推理分别运行，四个有状态服务各自管理 SQLite 数据库。

## Windows 首次运行

**完整演示需要项目压缩包和项目组单独提供的课程密钥（64 个十六进制字符）。** 课件和作业已加密放在项目中。系统会在本机创建 SQLite 数据库，无需安装 MySQL、手动导入 SQL 或申请模型 API 密钥。

### 1. 下载项目并安装

1. [下载 main 分支完整 ZIP](https://github.com/Qhzy1411/Course-Learning-QA-System/archive/refs/heads/main.zip)，右键选择“全部解压”。打开解压后同时包含 `setup.cmd`、`启动知行.cmd` 和 `imports` 文件夹的目录。请保留整个目录，勿在压缩包内直接运行脚本。
2. 安装 [Python 3.12 Windows 64 位版](https://www.python.org/downloads/release/python-31210/)，选择 **Windows installer (64-bit)**，安装时勾选 **Add python.exe to PATH**。已安装 Python 3.12 的电脑可跳过这一步。
3. 联网双击 [setup.cmd](setup.cmd)。脚本会安装依赖，下载并校验约 1.31 GB 的 Qwen 和 BGE 模型。看到 `Ready.` 后按任意键关闭安装窗口。完成安装后可离线演示。

### 2. 输入密钥，自动加载课程资料

双击 [启动知行.cmd](启动知行.cmd)。出现“组内课程密钥”提示后，复制项目组私下提供的密钥，粘贴到窗口并按回车。**粘贴时屏幕不会显示字符。** 直接按回车会进入公开示例模式。

首次使用完整资料时，启动窗口会依次显示以下信息。

```text
组内资料校验通过，本次新增 45 份资料。
课程知行已启动 http://127.0.0.1:8760 按 Ctrl+C 关闭
```

启动期间系统会校验并解密 [imports 中的 21 个分卷](imports/README.md)，将资料和索引写入 `data/team/`。默认演示模式还会生成 12 份自编练习，因此首次导入的 **45 份基础资料**加上练习后共 **57 份**。

**演示期间请保持启动窗口打开。** 浏览器没有自动打开时，手动访问 [http://127.0.0.1:8760/](http://127.0.0.1:8760/)。

### 3. 使用本机密码登录

首次启动会在 `启动知行.cmd` 旁生成 `.env` 文件。右键用记事本打开，根据下表复制相应行中 **等号右侧**的密码。每台电脑分别生成密码。

| 登录页选择 | 账号 | 在本机 `.env` 中查找 |
|---|---|---|
| 学生 A | `student` | `ATLAS_STUDENT_PASSWORD` |
| 学生 B | `peer` | `ATLAS_PEER_PASSWORD` |
| 管理员 | `admin` | `ATLAS_ADMIN_PASSWORD` |

首次演示建议选择“学生 A”。在“密码”栏填写本机密码，在“组内课程密钥”栏再次粘贴启动时的同一把密钥，点击“进入学习空间”。如需查看教师划重点和班级分析，退出后换用管理员账号及其对应密码。

### 4. 确认资料加载成功

进入 **大三上 → 软件工程 → 课程资料**，查看以下两处。

- **课件**共有 9 份，覆盖第 1 至 8 章和第 3 章补充讲座。打开“软件测试”可以查看课件原页。
- **课程作业**共有 5 份、180 题。打开“软件需求 · 课堂作业”可以切换 39 道题，作答后点击“查看参考答案”。

完成后可按下方的[演示流程](#演示流程)体验跨课检索、随堂自测和期末讲义。

### 5. 关闭与再次启动

回到启动窗口按 `Ctrl+C` 停止服务。下次双击 `启动知行.cmd`，输入原课程密钥，用同一台电脑上的账号密码登录即可。已导入且没有更新时，显示“本次新增 0 份资料”是正常现象。

### 常见问题

| 现象 | 处理方法 |
|---|---|
| 登录页显示“公开示例模式 · 组内资料已锁定” | 回到启动窗口按 `Ctrl+C`，重新启动并输入密钥。公开库和组内库相互独立，刷新网页无法切换。 |
| 提示“课程密钥错误”或“课程文件校验失败” | 先核对密钥是否完整。若提示分卷损坏或缺失，重新下载本版 ZIP，完整解压到新目录，保留旧目录中的个人数据。 |
| 提示“账号或密码有误” | 核对所选身份和当前项目目录下的 `.env`。密码只复制等号右侧的内容，`ATLAS_SECRET` 供服务间通信使用。 |
| 安装时出现 `Setup failed.` | 查看窗口上方的报错。确认已安装 Python 3.12 x64，可在命令提示符运行 `py -3.12 --version` 或 `python --version` 核对版本。若下载中断，恢复网络后重新运行 `setup.cmd`。 |

## 演示数据与隐私

| 运行方式 | 基础资料 | 本机数据目录 |
|---|---|---|
| 公开示例 | 1 份开放教材节选和 3 份公开练习 | `data/public/` |
| 组内演示 | 36 份课件、5 份作业和上述 4 份公开资料 | `data/team/` |

两种模式默认各增加 12 份自编练习。新建组内库覆盖大二上、大二下、大三上共 12 门课程，提供 2,698 张课件原页预览。部分课程仅收录选定章节，引用保留原页码和章号。

两名学生共享已发布的课程资料，个人文件、笔记、问答、复习讲义和自测记录按账号隔离。预置学习记录使用模拟数据。问答通过本机推理服务的 `POST /generate` 接口调用 Qwen，模型不可用时仍可查原文。

**课程密钥请单独私下传递。** 解锁后的 SQLite 数据库、备份和容器卷中包含可读正文。请限制本机目录访问权限，不要公开密钥、`.env`、数据库、日志或含组内资料的截图。密钥持有者可以复制资料，已分发的副本无法远程收回。

## 演示流程

| 顺序 | 演示操作 | 可观察结果 |
|---|---|---|
| 1 | 学生进入大三上·云计算，点选“容器编排和操作系统的资源调度有什么联系？”，点击提问 | 主课与大二下操作系统的原文分别标注学期、版本、位置。点击引用序号定位，再打开原页 |
| 2 | 阅读回答后开始自测，提交后对辨析题自评 | 5 道题含选择、填空、辨析、问答、迁移。期末讲义按资料章节归集问答、错题、笔记与教师重点 |
| 3 | 切到软件工程，问“什么是边界值分析？”，再问“考试时间是哪天？” | 前者可核对软件测试课件，后者缺少公开依据，会提示核实 |
| 4 | 大二上·数据结构与算法，选教材电子书或公开习题 | 阅读开放教材的中文节选和题面，查看来源。此路径也适合只有公开数据的副本 |
| 5 | 针对共享引用提交意见。退出后选管理员，切换到该引用所属课程 | 管理员核对引用、填写处理意见。原提问者可在引用反馈中查看 |
| 6 | 用临时自编 TXT 演示上传、预览、发布，修改内容后同名再次发布 | 同一资料保留一个当前版。旧版仅提供历史摘录。撤回会清理内容，请只对临时样本演示 |
| 7 | 软件工程 → 课程资料 → 课程作业 → 软件需求 | 共 39 题。点选答案或输入文字，再点“查看参考答案”。可切换题号，关闭时清空草稿，保留已判定的结果 |
| 8 | 云计算 → 期末讲义 → 云计算服务模式 | 展开第一题，按段对比三种服务模式，点击“查看幻灯片 3”核对原图 |

## 学习分析与知识图谱

### 课程知识图谱

| 软件工程 · 章节总览 | 云计算 · 概念关系 |
|:---:|:---:|
| [![软件工程八章知识图谱](docs/screenshots/graph-software-engineering.png)](docs/screenshots/graph-software-engineering.png) | [![云计算的服务、支撑技术与部署方式](docs/screenshots/graph-cloud-computing.png)](docs/screenshots/graph-cloud-computing.png) |

选择课程名称，查看进入该课程「知识图谱」时的桌面全图。

| 学期 | 课程 |
|---|---|
| 大三上 | [软件工程](docs/screenshots/graph-software-engineering.png) · [云计算](docs/screenshots/graph-cloud-computing.png) · [图像处理与机器视觉](docs/screenshots/graph-computer-vision.png) · [形式语言与自动机](docs/screenshots/graph-automata.png) |
| 大二下 | [操作系统](docs/screenshots/graph-operating-systems.png) · [计算机网络](docs/screenshots/graph-networks.png) · [算法设计与分析](docs/screenshots/graph-algorithms.png) · [机器学习](docs/screenshots/graph-machine-learning.png) · [汇编语言](docs/screenshots/graph-assembly.png) |
| 大二上 | [数据结构与算法](docs/screenshots/graph-data-structures.png) · [数据库](docs/screenshots/graph-databases.png) · [计算机组成原理](docs/screenshots/graph-computer-organization.png) |

### 从提问到复习

“容器编排和操作系统的资源调度有什么联系？”学生在云计算课上提问，系统同时引用大三上的云计算和大二下的操作系统资料。展开「解题说明与依据」，可以分别核对调度器如何为容器组选择节点、操作系统如何为就绪进程分配处理器时间。

[![云计算与操作系统的跨课问答及两处原文依据](docs/screenshots/cross-course-answer.png)](docs/screenshots/cross-course-answer.png)

| 界面 | 可以核对的内容 |
|---|---|
| [资料分歧](docs/screenshots/conflicting-sources.png) | 任务书要求通过教学平台提交，通知要求通过邮件提交。系统并列显示两段原文，提示学生向教师核实。 |
| [随堂自测](docs/screenshots/follow-up-quiz.png) | 围绕同一次提问，依次核对出处、补全关键条件、辨析适用范围、解释结论，再尝试迁移到另一门课。 |
| [个人期末讲义](docs/screenshots/revision-guide.png) | 同一个单元测试问题提问两次，讲义合并为一条并显示次数。错题可直接重做，已订正的题目保留记录。 |
| [个人学习回顾与错题巩固](docs/screenshots/learning-review.png) | 按知识点查看提问和练习情况。针对反复答错的题目，学生可以查看 AI 复习提示、迁移练习和原题解析。 |
| [教师端班级易错点](docs/screenshots/class-mistakes.png) | 教师查看首次答错人数，并区分重练正确、仍需巩固和尚未重练的学生人数，选择讲评重点。 |

截图使用桌面端公开示例、模拟学习记录和自编演示材料。组内课件须使用课程密钥解锁。

### 讲义与学习记录

期末讲义按资料章节合并个人学习内容和教师划定的重点。学生打开讲义时，本机 BGE 按有效问答、错题和本人笔记匹配相关讲解。同一条讲解可标注多种来源。没有相关学习记录或教师标注时，系统保留空白讲义。

管理员进入「资料管理」，在当前版本旁选择「划重点」。选择具体页，填写或修改复习问题和讲解，保存后本课学生可查看。可用「取消划重点」移除标注。演示模式按已收录的章节预置示例问答，标明「模拟教师划重点」。管理员可编辑或取消标注，重启后保留修改。课件数量仅描述演示库，后续仍可上传新资料。

- 进入「软件工程 → 知识图谱」，选择第 6 章对照黑盒与白盒测试，搜索“判定覆盖”定位分支覆盖，点页码查看原图。8 章共 70 个主题分组、357 个知识点条目。同名概念在不同章节分别定位。只有当前资料库中匹配到的课件页才提供链接。
- 其他课程可从自编练习的概念关系出发，查看题目讲解。选择「同页关联」可核对概念所在的资料页，查看跨课程出处。
- 默认用 `start.py` 首次启动时，12 门课各增加一份自编练习，共 36 题。学生 A 和 B 合计预置 72 条模拟问答、48 次自测和 24 条反馈。可从「继续学习」回看提问、重练错题和查看订正记录。重启保留已有记录。
- 首次启动前可设 `ATLAS_SHOWCASE=0` 跳过预置。指定 `ATLAS_DATA` 时默认跳过预置。开关只控制初始化，保留已有数据。
- 在「课程资料」完成有参考答案的共享作业。客观题选好后查看答案，文字题对照解析自评。打开「学习分析」核对各知识点的提问、练习和订正情况。在「期末讲义」展开错题可以重新作答，在「学习分析」查看本机 AI 建议。
- 管理员打开「班级分析 → 演示班级」，查看 24 名模拟学生的易错题、重练结果和讲评要点。切到「实际参与」后，仅汇总学生主动加入后完成的共享客观题。至少 5 人首次答错同一题才展示该题，每条重练路径也须达到 5 人。运行 `python -m pytest tests/test_learning.py tests/test_learning_scenarios.py tests/test_showcase.py` 检验人数门槛和数据隔离。运行 `python -m tools.check_demo --showcase --browser` 在临时库检查演示流程。
- `python -m tools.get_learning_models` 下载并校验 Qwen3.5-2B 与中文 BGE。资料服务首次启动在本机建立向量索引，索引生成期间仍可使用词项检索。设置 `ATLAS_NO_BGE=1` 可停用语义检索。安装模型后运行 `python -m tools.check_retrieval` 对比两种检索方式。

## 课堂并发验证

模型忙时，学生可以先查看原文。回答完成后页面自动更新，也可以从历史问答重新打开。个人记录相互隔离，班级分析仅汇总自愿参与的共享客观题。

在完成本机安装后，执行 `python -m tools.load_test --profile classroom` 可用临时库验证 500 个独立账号集中登录、同题及混合提问。另有 `lexical`、`hybrid`、`search` 和 `distinct` 四种场景。其中 `search` 经过网页“只查原文”的完整接口，`distinct` 逐一生成 500 个独立案例的答案，耗时较长。详见[实测结果与复跑命令](docs/软件测试/测试报告.md#load)。本机测试只访问回环地址，使用临时账号及合成资料。

## 项目文档

| 内容 | 入口 | 用途 |
|---|---|---|
| 需求分析 | [需求规格说明书](docs/需求分析/需求规格说明书.md) · [需求分析质量验证报告](docs/需求分析/需求分析质量验证报告.md) | 用户任务、图谱关系、检索依据、学习反馈和验收条件 |
| 系统架构 | [架构设计报告](docs/架构设计报告.md) | 服务边界、设计取舍、数据流、运行时序和部署 |
| 接口和状态 | [接口与数据设计](docs/接口与数据设计.md) | 权限、版本、事务、重传及故障恢复 |
| 软件测试 | [测试报告](docs/软件测试/测试报告.md#current) | 单元、集成与系统测试，黑盒用例、白盒覆盖率和复跑命令 |
| 运行入口 | [进程管理](start.py) · [部署配置](compose.yaml) · [浏览器界面](web/app.js) | 本机进程及可选容器部署 |
| 源码 | [网关](services/gateway.py) · [资料](services/catalog.py) · [检索](services/library.py) · [问答](services/qa.py) · [学习](services/study.py) · [推理](services/model.py) | 每个业务进程通过 HTTP 调用其他服务，四个独立数据库 |

本机以 Windows、Python 3.12、Flask、Waitress、SQLite FTS5、llama.cpp 运行。默认端口 8760—8764，均绑定回环地址。网关自动生成内部密钥，进程重启时更新。ATLAS_PORT 可整体平移端口，ATLAS_DATA 指定新数据目录。推理使用 [Qwen3.5-2B GGUF](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF) 的 Q4_K_M 权重，默认 6 个计算线程，ATLAS_THREADS 可调整。推理服务没有管理工具。检索、讲义和会话均在本机运行。

## 公开资料来源

- 电子教材与两道练习来自 Pat Morin 的 [Open Data Structures](https://opendatastructures.org/ods-java/)，采用 [CC BY 2.5 Canada](https://creativecommons.org/licenses/by/2.5/ca/)，中文改写并缩编。
- 云计算与机器学习的应用练习分别依据 [Kubernetes 调度器](https://kubernetes.io/zh-cn/docs/concepts/scheduling-eviction/kube-scheduler/) 和 [Google 机器学习速成课程](https://developers.google.com/machine-learning/crash-course/linear-regression/loss) 编写。

## 可选部署

只需检索、阅读和管理功能时，可跳过模型下载，在 PowerShell 中执行以下命令。首次安装模型时可再次运行 `setup.cmd`。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
.\.venv\Scripts\python.exe start.py --open
```

内置页图可直接阅读。自行上传 PPTX 并生成原页预览需要 Windows 桌面版 PowerPoint，失败时可查看提取的文字。容器环境或旧版 PPT 可先转为文本型 PDF。

### Docker Compose 组内模式

准备 `local/qwen35.gguf` 和 `local/bge`，启动 Docker Desktop Linux 引擎，先停止占用 8760 端口的本机服务。在 PowerShell 7 中执行以下命令，启动后访问本机学习空间。Compose 只将网关映射到回环地址。组内密钥传入网关和资料容器，Docker 管理员有权读取环境设置。

```powershell
.\.venv\Scripts\python.exe -m tools.init_env
$env:ATLAS_COURSE_KEY = Read-Host "输入组内课程密钥" -MaskInput
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

结束时在同一窗口执行 `docker compose down`，再执行 `Remove-Item Env:ATLAS_COURSE_KEY`。数据卷会保留。启动脚本也接受环境变量 `ATLAS_COURSE_KEY`，设置后会跳过启动窗口的密钥询问。

### 本机备份

停止服务后运行以下命令。公开库将 `team` 改为 `public`。备份会清除登录会话，保留业务内容。还原时请选择尚未创建的目标目录。

```powershell
.\.venv\Scripts\python.exe -m tools.backup local/backup-01 --source data/team
.\.venv\Scripts\python.exe -m tools.backup local/restored-01/team --source local/backup-01
$env:ATLAS_DATA = (Resolve-Path local/restored-01).Path
.\.venv\Scripts\python.exe start.py --open
```
