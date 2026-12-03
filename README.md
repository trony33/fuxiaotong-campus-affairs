# 福晓通

> 面向福州大学学生的校园事务智能办事助手

[在线体验](https://modao.cc/proto/RXDXHlcLto8ebhZYV3MNe8/sharing?view_mode=read_only&screen=rbpVaTLNX8pb7I5Z5) · [系统设计说明书](docs/奶娃工程_系统设计说明书.pdf) · [数据库设计说明书](docs/奶娃工程_数据库设计说明书.pdf)

![福晓通桌面端界面](evidence/viewport-1440.png)

## 项目简介

校园事务信息分散在学校官网、学院通知和不同业务入口中。福晓通将政策查询、流程指引、材料准备和时间提醒整合到一个工作台，让学生能更快找到适用规则，并获得清晰、可执行的下一步建议。

首期聚焦三类高频事务：

- 请假与销假
- 国家奖学金
- 优秀学生综合奖学金

## 核心功能

- **智能问答**：围绕具体校园事务给出分步骤办理建议。
- **政策溯源**：回答展示政策来源、发布部门和核验状态。
- **办事指南**：按事务类型浏览、筛选和搜索政策。
- **材料清单**：将办理要求整理为可勾选的准备清单。
- **提醒中心**：记录需要关注的截止时间和后续动作。
- **历史与收藏**：保存问答记录及常用政策。
- **个性化画像**：结合培养层次、年级和校区展示更匹配的信息。
- **政策管理**：展示政策版本、核验状态和更新入口。

## 产品方案（Beta 全栈实现）

福晓通采用“结构化政策知识库 + 单事务领域 Agent + 7 大受控工具 + 证据门禁”的全栈架构（FastAPI + SQLAlchemy + React/TypeScript）：

- **输入安全与意图追问**：自动拦截越界/提示词注入/代审批请求；请假等场景缺失关键条件时仅追问最关键一项并支持多轮上下文补全。
- **受控工具与证据门禁**：Agent 只能通过白名单工具检索 `PUBLISHED` 且未过期的政策版本，动态截止日期自动标黄防编造，待核验/已过期/本研不匹配自动保守降级，所有工具调用全程写入 `tool_call_log`。
- **可插拔模型与离线兜底**：通过 `backend/.env` 配置任意 OpenAI 兼容大模型（DeepSeek / 通义千问 / OpenAI / Ollama），未配置密钥或网络超时时自动无缝降级到确定性领域合成引擎，确保现场演示稳定。
- **领域定制前后 A/B 对比实验室**：同屏对比通用模型裸答与福晓通领域 Agent 的结论精度、风险暴露、版本溯源与动作闭环。
- **知识治理双人核验**：管理端强制执行“录入员 ≠ 核验员”职责分离，发布新版本保留旧版本归档，历史回答引用不可篡改。

> 声明：本系统为校园事务信息服务与办事准备辅助工具，不直接接入学校审批系统；具体政策以学校最新官方文件为准。

## 快速运行（Beta 全栈版）

### 方式一：Windows 一键启动（推荐发布会现场使用）

```powershell
.\scripts\start-beta.ps1
```

脚本会自动初始化虚拟环境、构建前端并启动单端口服务，随后访问 <http://127.0.0.1:8000>（接口文档：<http://127.0.0.1:8000/docs>）。

### 方式二：Docker Compose 部署

```bash
docker compose up --build -d
```

### 方式三：运行自动化单元测试与覆盖率报告

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -v --cov=app --cov-report=term-missing
```

### 保留的 Alpha 原型体验

- **墨刀原型**：<https://modao.cc/proto/RXDXHlcLto8ebhZYV3MNe8/sharing?view_mode=read_only&screen=rbpVaTLNX8pb7I5Z5>
- **本地离线原型**：`python -m http.server 8000 -d prototype`

## 设计与冲刺文档

| 文档 | 内容 |
|---|---|
| [Beta 冲刺博客稿](beta-sprint/奶娃工程-beta冲刺.md) | Alpha 问题复盘、领域 Agent 对比案例、自动化测试结果与成员体会模板 |
| [发布会演讲与体验脚本](beta-sprint/release-presentation-script.md) | 发布会演讲流程、现场随机抽取两位同学的体验任务卡与高频 Q&A |
| [公网部署与手机 PWA 安装指南](docs/deploy-guide.md) | Render / Zeabur 免费 Docker 上线教程与 iOS/Android 桌面安装步骤 |
| [系统设计说明书](docs/奶娃工程_系统设计说明书.pdf) | 系统架构、Agent 流程、接口、部署、安全及 UML 设计 |
| [数据库设计说明书](docs/奶娃工程_数据库设计说明书.pdf) | ER 模型、关系模型、ORM 映射、索引、权限及 Agent 数据边界 |
| [团队博客稿](blog-post.md) | 项目原型设计与概要设计说明 |
| [Alpha 冲刺材料](alpha-sprint/README.md) | 冲刺计划、14 天日志、测试计划、Vlog 脚本、答辩材料和提交门禁 |
| [Alpha 答辩 PPT](docs/alpha-sprint-defense.pptx) | Alpha 冲刺答辩材料 |
| [`diagrams/`](diagrams/) | 用例图、活动图、类图、时序图、协作图及数据库图示 |

## 目录结构

```text
.
├─ backend/             # FastAPI 后端、ORM 模型、领域 Agent 引擎与 pytest 自动化测试
├─ frontend/            # React + TypeScript + Vite 前端全栈界面
├─ beta-sprint/         # Beta 冲刺博客稿与发布会演讲/体验脚本
├─ prototype/           # Alpha 阶段可交互静态原型（保留兼容）
├─ docs/                # 正式设计说明书 PDF 与答辩材料
├─ diagrams/            # UML 与数据库图示
├─ evidence/            # 原型与文档验证记录
├─ alpha-sprint/        # Alpha 冲刺计划、日志、测试与博客材料
├─ .github/workflows/   # Alpha 文档检查与 Beta 全栈测试 CI
├─ scripts/             # 一键启动、图示、文档构建与验证脚本
├─ Dockerfile           # 单端口容器化部署镜像
├─ docker-compose.yml   # Docker Compose 编排配置
└─ README.md            # 项目说明
```

## 团队

**奶娃工程**

052403146-蔡明润、102401603-张馨恬、102401606-黄丽婷、102401416-唐捷、102401605-王乐禾、102401502-王钰涵、152402217-陈霁然、102401403-潘岳、102401601-李佳雨。
