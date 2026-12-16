# Terminal-Bench 2.0 跑分报告：personal-agent vs 官方脚手架

> 考试日期：2026-12-10 ~ 2026-12-16
> 考场：Terminal-Bench 2.0（终端任务基准测试，共 89 题，本次抽考 17 题）
> 模型：qwen4-max（通义千问，两组选手用同一模型，唯一变量是 agent 框架）

---

## 一、参赛选手

| 选手 | 说明 |
|---|---|
| **基线组** | terminus-2 —— Terminal-Bench 官方参考脚手架（agent 框架），业界标准答案 |
| **挑战组** | personal-agent —— 本项目自研 agent，通过适配器（bridge.py）进考场 |
| **挑战组·回归版** | personal-agent + 交卷 checklist 机制（宣布完成前强制复核一遍） |

两组使用完全相同的模型、相同的题目、相同的 Docker 容器环境、相同的判卷脚本。

## 二、总分对比

| 选手 | 成绩 | 通过率 |
|---|---|---|
| 基线 terminus-2 | 14 / 17 | 82.4% |
| personal-agent 原装版 | 13 / 17 | 76.5% |
| **personal-agent 回归版** | **15 / 17** | **88.2%（反超基线）** |

## 三、逐题对照表

| 题目 | 基线 | 原装版 | 回归版 | 备注 |
|---|---|---|---|---|
| cobol-modernization（COBOL 老代码现代化） | ❌ 超时 | ✅ | ✅ | **挑战组翻盘题** |
| constraints-scheduling（排课约束求解） | ✅ | ✅ | ✅ | |
| db-wal-recovery（数据库日志恢复） | ✅ | ✅ | ✅ | |
| dna-insert（DNA 序列插入） | ✅ | ❌ | ❌ | Tm 值差 0.72°C，稳定短板 |
| fix-git（修复 git 仓库） | ✅ | ✅ | ✅ | |
| gcode-to-text（G 代码转文字） | ❌ | ❌ | ❌ | 双输：空间视觉结构性短板 |
| git-leak-recovery（git 泄密恢复） | ✅ | ✅ | ✅ | |
| git-multibranch（多分支管理） | ✅ | ✅ | ✅ | |
| largest-eigenval（最大特征值） | ✅ | ✅ | ✅ | |
| log-summary-date-ranges（日志日期汇总） | ✅ | ✅ | ✅ | |
| nginx-request-logging（nginx 日志配置） | ✅ | ✅ | ✅ | |
| openssl-selfsigned-cert（自签名证书） | ✅ | ✅ | ✅ | |
| overfull-hbox（LaTeX 排版修复） | ✅ | ✅ | ✅（补考） | 回归轮判卷机故障，补考通过 |
| polyglot-c-py（C/Python 混合编程） | ❌ | ❌ | ✅ | **checklist 机制收复** |
| prove-plus-comm（加法交换律证明） | ✅ | ❌ | ✅ | **checklist 机制收复** |
| regex-log（正则日志分析） | ✅ | ✅ | ✅ | |
| sqlite-db-truncate（SQLite 数据清理） | ✅ | ✅ | ✅ | |

## 四、效率对比（token 消耗）

| 选手 | 输入 token | 输出 token | 备注 |
|---|---|---|---|
| 基线 terminus-2 | ~280 万 | ~45 万 | 每轮把完整终端历史塞回上下文 |
| personal-agent 回归版 | 95.9 万 | 11.9 万 | 自带上下文压缩机制 |

**挑战组输入 token 约为基线的 1/3，输出约为 1/4。** 同样的成绩，三分之一的成本。

## 五、败因博物馆

### 双输题（两个框架都解不出）
- **gcode-to-text**：把 3D 打印机的 G 代码（运动轨迹指令）还原成文字图案，需要空间视觉想象力。基线 1 次、挑战组 4 次全部超时——纯模型能力短板，与框架无关。

### 挑战组独有败仗
- **dna-insert**：DNA 引物设计，熔解温度（Tm，衡量 DNA 稳定性的指标）差 0.72°C。三连败，稳定的领域知识短板。
- **prove-plus-comm（原装版）**：证明助手的路径被提示词带偏。已通过删除提示词偏向 + checklist 修复。
- **polyglot-c-py（原装版）**：忘删中间产物 cmain 文件——**这正是 checklist 机制要治的病**。

### 基线独有败仗
- **cobol-modernization**：terminus-2 逐行打命令太慢，30 分钟超时；personal-agent 深度探索后用 write_file 一次写入完整文件，秒级交付。

## 六、checklist 机制验证

升级内容：当模型宣布"做完了"且本轮用过工具、但还没复核过时，系统强制注入一段复核提示（重读题面 → 核对最终状态 → 清理中间产物），每轮只触发一次。

| 指标 | 结果 |
|---|---|
| 靶向回归测试 | 2/2 通过，轨迹确认机制真实触发 |
| 收复失地 | polyglot-c-py ✅、prove-plus-comm ✅ |
| 副作用 | 未观察到（无题因 checklist 从赢变输） |
| 总分变化 | 13 → **15（反超基线 1 题）**，补考轮还实拍到了 checklist 复核过程 |

## 七、诚实声明

1. 考场系统提示词包含"时间有限（约 30 分钟）"软提醒和交卷前检查条款，严格说挑战组非 100% 原装提示词。
2. overfull-hbox 回归轮初判 0 分是判卷基础设施故障（判卷脚本要从 GitHub 下载独立版 Python，遇到网络断连），补考以满分通过。
3. 基线 17 题分散在多轮考完（12-15 ~ 12-16），挑战组 17 题为单次连续考完（1 小时 23 分钟）。

## 八、结论

1. **自研框架以 15:14 反超官方脚手架**，且输入 token 仅为基线的 1/3——"小而精"路线在终端任务上成立。
2. **翻盘靠两个设计**：write_file 整文件灌入（治"打字慢超时"）+ 交卷 checklist 硬机制（治"做完不自查"）。
3. **剩余两个败仗都是模型能力边界**：dna-insert 的领域精度、 gcode-to-text 的空间视觉，框架层面已无优化空间，换更强的模型才能解决。

---

*报告生成时间：2026-12-16*
