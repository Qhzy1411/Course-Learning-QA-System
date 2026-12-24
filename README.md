# 知行 · 面向课程学习的智能问答与知识检索系统

v1.4 ｜ Python 3.12 x64 ｜ Windows 本机演示

学生可以跨学期查找原文、核对回答的引用、完成自测并整理个人复习讲义。课程管理员负责资料预览、发布、停用、撤回和引用反馈。网关、课程资料与检索、问答、学习记录、模型推理分别运行，四个有状态服务各自管理 SQLite 数据库。

## 第一次运行

1. 安装 Python 3.12 x64，确保命令行可使用 `py -3.12` 或 `python`。获取完整项目后，在根目录双击 [setup.cmd](setup.cmd)。脚本安装依赖，下载约 1.12 GB 的本地 Qwen 权重并校验摘要。已有同名模型会先校验。
2. 双击 [启动知行.cmd](启动知行.cmd)。在启动窗口粘贴组内课程密钥并回车，输入时屏幕不显示字符。直接回车进入公开示例模式。
3. 等待浏览器打开 [学习空间](http://127.0.0.1:8760/)。首次启动会在项目根目录生成 `.env`。用文本编辑器打开，按下表找到本机密码。组内模式登录时还需填写同一把课程密钥。
4. 结束演示时回到启动窗口按 Ctrl+C。切换公开模式和组内模式需要重启。

| 登录身份 | 账号 | 本机密码所在行 |
|---|---|---|
| 学生 A | student | ATLAS_STUDENT_PASSWORD |
| 学生 B | peer | ATLAS_PEER_PASSWORD |
| 管理员 | admin | ATLAS_ADMIN_PASSWORD |

**密钥仅在组内私下传递。** 请勿把密钥、`.env`、数据库、日志或演示截图上传到公共仓库。每台电脑独立生成账号密码。两名学生可阅读相同的已发布课程资料，个人文件、笔记、问答、复习讲义和自测记录按账号隔离。

| 运行方式 | 可用内容 | 本机数据目录 |
|---|---|---|
| 公开示例 | 1 份开放教材节选、6 份公开练习，共 7 份 | `data/public/` |
| 组内演示 | 包含公开示例，共 43 份，覆盖大二上、大二下、大三上的 18 门课程 | `data/team/` |

问答通过本机推理服务的 `POST /generate` 接口调用 Qwen，无需外部模型 API 密钥。下载模型后可离线运行。模型不可用时仍可查原文。

组内资料由 [加密文件及清单](imports/README.md) 在本机重建，包含 31 份课件、2,224 张静态页图、5 份作业共 180 题。14 门课各有 1 至 3 份课件，其余 4 门提供应用练习。原文定位保留原页码和章号，部分章节跳号。个人历史、私人笔记和个人复习资料均不随项目分发。

仓库中的课件和作业以密文保存。解锁后本机 SQLite 数据库、备份和容器卷中有可读正文。请使用受信任的个人设备并限制目录访问。密钥持有者可以复制资料，已分发的副本无法远程收回。

## 演示流程

| 顺序 | 演示操作 | 可观察结果 |
|---|---|---|
| 1 | 学生进入大三上·云计算，点选“容器编排和操作系统的资源调度有什么联系？”，点击提问 | 主课与大二下操作系统的原文分别标注学期、版本、位置。点击引用序号定位，再打开原页 |
| 2 | 将回答标为复习要点，开始自测，提交后对辨析题自评 | 5 道题含选择、填空、辨析、问答、迁移。期末讲义按资料章节归集问题、标记和作答结果 |
| 3 | 切到软件工程，问“什么是边界值分析？”，再问“考试时间是哪天？” | 前者可核对软件测试课件，后者缺少公开依据，会提示核实 |
| 4 | 大二上·数据结构与算法，选教材电子书或公开习题 | 阅读开放教材的中文节选和题面，查看来源。此路径也适合只有公开数据的副本 |
| 5 | 针对共享引用提交意见。退出后选管理员，切换到该引用所属课程 | 管理员核对引用、填写处理意见。原提问者可在引用反馈中查看 |
| 6 | 用临时自编 TXT 演示上传、预览、发布，修改内容后同名再次发布 | 同一资料保留一个当前版。旧版仅提供历史摘录。撤回会清理内容，请只对临时样本演示 |
| 7 | 软件工程 → 课程资料 → 课程作业 → 软件需求 | 共 39 题。点选答案或输入文字，再点“查看参考答案”。可切换题号，关闭作业后清空本次作答 |
| 8 | 云计算 → 期末讲义 → 云计算服务模式 | 展开第一题，按段对比三种服务模式，点击“查看幻灯片 3”核对原图 |

## 基线索引

| 内容 | 入口 | 用途 |
|---|---|---|
| 场景及架构 | [架构设计](docs/01-架构设计.md) | 4+1 视图、服务边界及调用顺序 |
| 决策和实施 | [决策与阶段](docs/02-决策与阶段.md) | Q1—4、ADR01—04、阶段任务和测试条件 |
| 接口和状态 | [接口与数据设计](docs/03-接口与数据设计.md) | 权限、状态、事务、重传、失败恢复及示例 |
| 验证与验收 | [验证与交接](docs/04-验证与交接.md) | 自动化结果、问题修复、人工评审范围 |
| 运行入口 | [进程管理](start.py) · [部署配置](compose.yaml) · [浏览器界面](web/app.js) | 本机进程及可选容器部署 |
| 源码 | [网关](services/gateway.py) · [资料](services/catalog.py) · [检索](services/library.py) · [问答](services/qa.py) · [学习](services/study.py) · [推理](services/model.py) | 每个业务进程通过 HTTP 调用其他服务，四个独立数据库 |

本机以 Windows、Python 3.12、Flask、Waitress、SQLite FTS5、llama.cpp 运行。默认端口 8760—8764，均绑定回环地址。网关自动生成内部密钥，进程重启时更新。ATLAS_PORT 可整体平移端口，ATLAS_DATA 指定新数据目录。推理使用 [Qwen2.5-1.5B-Instruct GGUF](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) 的 Q4_K_M 权重，默认 6 个计算线程，ATLAS_THREADS 可调整。推理服务没有管理工具。检索、讲义和会话均在本机运行。

## 公开资料来源

- 电子教材与两道练习来自 Pat Morin 的 [Open Data Structures](https://opendatastructures.org/ods-java/)，采用 [CC BY 2.5 Canada](https://creativecommons.org/licenses/by/2.5/ca/)，中文改写并缩编。
- 另五道应用练习依据 [Kubernetes 调度器](https://kubernetes.io/zh-cn/docs/concepts/scheduling-eviction/kube-scheduler/)、[Google 机器学习速成课程](https://developers.google.com/machine-learning/crash-course/linear-regression/loss)、[Microsoft IoT for Beginners](https://github.com/microsoft/IoT-For-Beginners/tree/main/1-getting-started/lessons/1-introduction-to-iot)、[Nand to Tetris](https://www.nand2tetris.org/project01) 和 [W3C Privacy Principles](https://www.w3.org/TR/privacy-principles/#data-minimization) 自编。机器学习、物联网、硬件课程设计、计算机伦理目前各有一份应用练习。

## 可选部署

只需检索、阅读和管理功能时，可跳过模型下载，在 PowerShell 中执行以下命令。首次安装模型时可再次运行 `setup.cmd`。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
.\.venv\Scripts\python.exe start.py --open
```

内置页图可直接阅读。自行上传 PPTX 并生成原页预览需要 Windows 桌面版 PowerPoint，失败时可查看提取的文字。容器环境或旧版 PPT 可先转为文本型 PDF。

### Docker Compose 组内模式

准备 `local/model.gguf` 和 Docker Desktop Linux 引擎，先停止占用 8760 端口的本机服务。在 PowerShell 7 中执行以下命令，启动后访问本机学习空间。Compose 只将网关映射到回环地址。组内密钥传入网关和资料容器，Docker 管理员有权读取环境设置。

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
