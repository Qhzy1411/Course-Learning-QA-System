# 知行 · 面向课程学习的智能问答与知识检索系统

v2.4 ｜ Python 3.12 x64 ｜ Windows 本机演示

学生可以跨学期查找原文、核对回答的引用、完成自测并整理个人复习讲义。课程管理员负责资料预览、发布、停用、撤回和引用反馈。网关、课程资料与检索、问答、学习记录、模型推理分别运行，四个有状态服务各自管理 SQLite 数据库。

## 第一次运行

1. 安装 Python 3.12 x64，确保命令行可使用 `py -3.12` 或 `python`。获取完整项目后，在根目录双击 [setup.cmd](setup.cmd)。脚本安装依赖，下载约 1.31 GB 的 Qwen 和 BGE 权重并校验摘要。已有同名模型会先校验。
2. 双击 [启动知行.cmd](启动知行.cmd)。在启动窗口粘贴组内课程密钥并回车，输入时屏幕不显示字符。直接回车进入公开示例模式。
3. 等待浏览器打开 [学习空间](http://127.0.0.1:8760/)。首次启动会在项目根目录生成 `.env`。用文本编辑器打开，按下表找到本机密码。组内模式登录时还需填写同一把课程密钥。
4. 结束演示时回到启动窗口按 Ctrl+C。切换公开模式和组内模式需要重启。

| 登录身份 | 账号 | 本机密码所在行 |
|---|---|---|
| 学生 A | student | ATLAS_STUDENT_PASSWORD |
| 学生 B | peer | ATLAS_PEER_PASSWORD |
| 管理员 | admin | ATLAS_ADMIN_PASSWORD |

**密钥仅在组内私下传递。** 请勿把密钥、`.env`、数据库、日志或含组内资料的截图上传到公共仓库。每台电脑独立生成账号密码。两名学生可阅读相同的已发布课程资料，个人文件、笔记、问答、复习讲义和自测记录按账号隔离。

| 运行方式 | 基础资料（默认演示另加 12 份自编练习） | 本机数据目录 |
|---|---|---|
| 公开示例 | 1 份开放教材节选、3 份公开练习，共 4 份 | `data/public/` |
| 组内演示 | 新建库包含公开示例，共 45 份，覆盖大二上、大二下、大三上的 12 门课程 | `data/team/` |

问答通过本机推理服务的 `POST /generate` 接口调用 Qwen，无需外部模型 API 密钥。下载模型后可离线运行。模型不可用时仍可查原文。

组内资料由 [加密文件及清单](imports/README.md) 在本机重建，包含 36 份课件、2,698 张静态页图、5 份作业共 180 题。软件工程有 9 份课件，覆盖第 1 至 8 章和第 3 章补充讲座。另有 10 门课各提供 1 至 3 份课件，机器学习提供应用练习。原文定位保留原页码和章号，部分章节跳号。个人历史、私人笔记和个人复习资料均不随项目分发。

仓库中的课件和作业以密文保存。解锁后本机 SQLite 数据库、备份和容器卷中有可读正文。请使用受信任的个人设备并限制目录访问。密钥持有者可以复制资料，已分发的副本无法远程收回。

### 从旧版升级

拉取分支后重新运行 `setup.cmd`，沿用原组内密钥启动。系统按清单补充课程资料，保留既有数据库里的课程、个人记录和资料状态。旧库可能仍含本次移出演示清单的课程。

若需展示与新安装一致的 12 门课程，可在项目目录打开新 PowerShell 窗口，执行以下命令，输入原密钥。数据保存在独立目录中，关闭该窗口后按原方式启动即可回到旧库。

```powershell
$env:ATLAS_DATA = Join-Path $PWD 'data/demo-v24'
$env:ATLAS_SHOWCASE = '1'
.\.venv\Scripts\python.exe start.py --open
```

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

[学习回顾示例](docs/screenshots/public-insights.png) · [手机端知识图谱](docs/screenshots/public-testing-mobile.png)

期末讲义按资料章节合并个人学习内容和教师划定的重点。学生打开讲义时，本机 BGE 按有效问答、错题和本人笔记匹配相关讲解。同一条讲解可标注多种来源。没有相关学习记录或教师标注时，系统保留空白讲义。

管理员进入「资料管理」，在当前版本旁选择「划重点」。选择具体页，填写或修改复习问题和讲解，保存后本课学生可查看。可用「取消划重点」移除标注。演示模式按已收录的章节预置示例问答，标明「模拟教师划重点」。管理员可编辑或取消标注，重启后保留修改。课件数量仅描述演示库，后续仍可上传新资料。

- 进入「软件工程 → 知识图谱」，选择第 6 章对照黑盒与白盒测试，搜索“判定覆盖”定位分支覆盖，点页码查看原图。8 章共 70 个主题分组、357 个知识点条目。同名概念在不同章节分别定位。只有当前资料库中匹配到的课件页才提供链接。
- 其他课程可从自编练习的概念关系出发，查看题目讲解。选择「同页关联」可核对概念所在的资料页，查看跨课程出处。
- 默认用 `start.py` 首次启动时，12 门课各增加一份自编练习，共 36 题。学生 A 和 B 合计预置 72 条模拟问答、48 次自测和 24 条反馈。可从「继续学习」回看提问、重练错题和查看订正记录。重启保留已有记录。
- 首次启动前可设 `ATLAS_SHOWCASE=0` 跳过预置。指定 `ATLAS_DATA` 时默认跳过预置。开关只控制初始化，保留已有数据。
- 在「课程资料」完成有参考答案的共享作业。客观题选好后查看答案，文字题对照解析自评。打开「学习分析」核对各知识点的提问、练习和订正情况。在「期末讲义」展开错题可以重新作答，在「学习分析」查看本机 AI 建议。
- 管理员打开「班级分析 → 演示班级」，查看 24 名模拟学生的易错题、重练结果和讲评要点。切到「实际参与」后，仅汇总学生主动加入后完成的共享客观题。至少 5 人首次答错同一题才展示该题，每条重练路径也须达到 5 人。运行 `python -m pytest tests/test_learning.py tests/test_showcase.py` 检验人数门槛和数据隔离。运行 `python -m tools.check_demo --showcase --browser` 在临时库检查演示流程。
- `python -m tools.get_learning_models` 下载并校验 Qwen3.5-2B 与中文 BGE。资料服务首次启动在本机建立向量索引，索引生成期间仍可使用词项检索。设置 `ATLAS_NO_BGE=1` 可停用语义检索。安装模型后运行 `python -m tools.check_retrieval` 对比两种检索方式。

## 基线索引

| 内容 | 入口 | 用途 |
|---|---|---|
| 课程学习改进 | [课程检索与学习反馈设计](docs/05-课程检索与学习反馈设计.md) | 混合检索、图谱、错题回练、个人授权与班级统计 |
| 场景及架构 | [架构设计](docs/01-架构设计.md) | 4+1 视图、服务边界及调用顺序 |
| 决策和实施 | [决策与阶段](docs/02-决策与阶段.md) | Q1—4、ADR01—04、阶段任务和测试条件 |
| 接口和状态 | [接口与数据设计](docs/03-接口与数据设计.md) | 权限、状态、事务、重传、失败恢复及示例 |
| 验证与验收 | [验证与交接](docs/04-验证与交接.md) | 自动化结果、问题修复、人工评审范围 |
| 软件测试 | [测试报告](docs/软件测试/测试报告.md) | 操作步骤、验收条件、浏览器复测、并发检索与运行记录 |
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
