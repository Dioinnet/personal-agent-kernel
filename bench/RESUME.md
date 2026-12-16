# Terminal-Bench 实验 · 断点存档（2026-12-16 晚）

## 路线 B 收官：personal-agent 15/17（88.2%）反超基线 terminus-2 14/17（82.4%）

最终对照（同模型 qwen4-max、同判卷）：
- 双赢 12 题，双输 1 题（gcode-to-text，空间视觉结构性短板）
- 我赢：cobol-modernization（基线打字慢超时；write_file 秒交付）
- 基线赢：dna-insert（Tm 差 0.72°C，领域精度短板，三连败实锤）
- checklist 机制收复：polyglot-c-py ✅、prove-plus-comm ✅
- overfull-hbox 回归轮判卷机故障（GitHub 断连），补考满分通过；补考轨迹实拍到 checklist 复核过程（"Overfull: 0 Errors: 0"后逐条核对题面）

**效率**：回归版 17 题共输入 95.9 万 / 输出 11.9 万 token，约为基线的 1/3 和 1/4。总耗时 1h23m。

**完整报告**：`bench/REPORT.md`（A/B 对照表、败因博物馆、checklist 验证、诚实声明）

**已上线的升级**：core.py 交卷 checklist 硬机制（FINAL_CHECK_PROMPT，宣布完成且用过工具且未复核时强制注入，每轮一次）+ bridge.py 考场提示词删路径偏向。

**下一步候选**：时间感知硬注入（cobol 类保险丝）、medium 铺量（剩 40+ 题，先查 Dockerfile 有无 github 依赖）、dna-insert 类领域精度题需要模型侧解决。

## 基线逐题成绩存档（terminus-2 + qwen4-max，2 倍超时）：17 题 14 胜 3 负（82.4%）

**easy 3/4**：fix-git ✅ prove-plus-comm ✅ overfull-hbox ✅ cobol-modernization ❌（过度探索超时）
**medium 10/13**：
- ✅ constraints-scheduling(6步) git-multibranch(19步) regex-log(8步) sqlite-db-truncate(10步) db-wal-recovery(10步) dna-insert(12步) largest-eigenval(27步) log-summary-date-ranges(8步) nginx-request-logging(8步) openssl-selfsigned-cert
- ❌ polyglot-c-py（解法对但留编译产物 cmain，"没收拾桌面"）
- ❌ gcode-to-text（两次超时：把 G-code 投影成字符画逐字母 OCR，路线对但太烧时间——空间视觉是文本接口模型结构性短板）
- ⏸️ git-leak-recovery **未出有效成绩**：环境连挂两次（challenge-setup.sh CRLF 已修、镜像已重建），第三次考时撞上 qwen 额度午夜断供（PermissionDeniedError）→ **续费后第一优先补考**

**三种败法归档**：①过度探索无时间预算 ②交卷前缺自查 ③空间视觉任务低效

## 今晚新增环境经验
- **LFS 检查要看文件头不看大小**：`version https://git-lfs...` 占位符有 131 字节，按"<130 字节可疑"会漏网（gcode 就是这么漏的）
- **CRLF 杀 shell**：Windows 克隆的 .sh 在容器里跑前要 `sed -i 's/\r$//'`（git-leak-recovery 已修， Dockerfile 里有示范）
- **官方预构建镜像可直拉**：`alexgshaw/*:20251031` 走阿里云加速器能拉下来（gcode 意外自愈证实）；但 `python:3.11-slim` 曾全通道卡死（12-15 晚），multi-source-data-merger 因此暂缓（它的 pyarrow17 无 cp313 轮子，不能换 3.13 基础镜像）
- **PermissionDeniedError = API 额度没了**；EnvironmentStartTimeoutError 先查本地镜像在不在（harbor 找不到会去 Docker Hub 硬拉→卡死）
- 构建循环里 `| tail -2` 会掩盖失败——以后构建后必须 `docker images` 核对再开考

## 待办（续费后）
1. `./run_tb.sh qwen git-leak-recovery`（镜像已就绪，直接考）
2. 补 multi-source-data-merger（等 python:3.11-slim 能拉，或找离线导入方案）
3. medium 继续铺量（剩余约 40 题，先查 Dockerfile 有无 github/HF 依赖）
4. 路线 B：给自建 agent 写 Harbor BaseAgent 适配器；两个改进点已有靶子——时间感知提示 + 交卷 checklist

## 历史成绩细节
jobs 目录：17-38-10（fix-git/prove-plus-comm）、17-48-18（cobol/overfull）、18-36-09（medium 首批 5 题）、21-18-08（medium 二批 6 题有效）、22-49-09（gcode 有效 0 分）、23-33-41（额度断供，无效）

## 路线 B 首战（2026-12-16 下午）：personal-agent 原装版 vs terminus-2 基线

**总比分：我的 agent 13/17（76.5%） vs 基线 14/17（82.4%）**——基线多赢 1 题，但我的 agent 赢回了基线的超时死题，且全面更快更省 token。

正面对照（同模型 qwen4-max、同判卷）：
- 双赢 12 题：fix-git、constraints-scheduling、git-multibranch、regex-log、sqlite-db-truncate、db-wal-recovery、largest-eigenval、log-summary-date-ranges、nginx-request-logging、openssl-selfsigned-cert、overfull-hbox、git-leak-recovery
- 双输 2 题：gcode-to-text（空间视觉结构性短板×3 次实锤）、polyglot-c-py（**两个框架犯一模一样的错**：留编译产物 cmain → 软提示救不了"交卷不自查"，硬机制必要性铁证）
- 我赢 1 题：cobol-modernization（基线打字慢超时；我的 agent 同样深探索但 write_file 秒交付 → "探索→交付转换成本"是框架真实分差来源）
- 基线赢 2 题：dna-insert（Tm 差 0.72°C 惜败，领域精度运气题）、prove-plus-comm（**我的考场提示词埋了"通常是 /app"的偏向，它把答案写错目录**——提示词污染活教材，以后提示词里禁止举例路径）

效率：fix-git 我的 agent 5 步/74 秒/输入 1.05 万 token vs 基线 7 步/约 2 分钟。

**关键工程事件**：幽灵线程事件——harbor 超时收卷不杀 agent 线程，孤儿线程继续调工具污染后续考场（db-wal、dna 首轮败仗均因此无效）。修复：core.py 主循环加 `_stop_requested` 检查 + bridge.py 收卷闸（cancelled event）。此后成绩可信。

**适配器**：`bench/myagent/bridge.py`（BaseAgent 实现，宿主大脑+容器手脚，write_file 走 base64 整文件灌入）；启动 `./run_tb.sh mine 题1,题2`。**注意**：考场提示词含"时间有限约30分钟"软提醒，严格说不算 100% 原装，报告需标注。

**下一步（路线 B 升级，按证据排序）**：
1. 交卷 checklist 硬机制（polyglot 双框架同错 → 铁证必要）
2. 时间感知硬注入（cobol 类题的保险丝）
3. 考场提示词去路径偏向（prove-plus-comm 教训）
4. 每个机制上线后在 17 题上回归重测

---

## 早前记录（基线测绘，2026-12-15 晚~16 凌晨）

**easy 题库：3/4**
- fix-git ✅（7 步，reflog 找回悬挂提交，教科书级）
- prove-plus-comm ✅（6 步，Coq 归纳证明一次编译通过）
- overfull-hbox ✅
- cobol-modernization ❌ **超时**：21 步全是逆向工程分析（质量极高），但一个字 Python 没写就打铃了 → 经典"过度探索"死法

**medium 首批：4/5（job: 2026-12-15__18-36-09，37 分钟）**
- constraints-scheduling ✅（6 步）
- git-multibranch ✅（19 步，nginx+ssh+git 复杂环境）
- regex-log ✅（8 步）
- sqlite-db-truncate ✅
- polyglot-c-py ❌ **差一个动作**：解法完全正确（C/Python 双语言单文件、装了 libc6-dev、测了 N=0~100000），但最后在 /app/polyglot 里留了编译产物 cmain，判卷要求目录里只有 main.py.c → "做完没收拾桌面"死法

**总账：9 题 7 胜（78%），两种败法都不是能力问题：①时间预算失衡 ②结尾缺自查**

## 环境经验（已固化）

**国内网络补丁配方**（打在每个题的 environment/Dockerfile，标 `[CN-NETWORK-PATCH]`）：
- apt 源换 `https://mirrors.ustc.edu.cn`（**必须 HTTPS**，HTTP 大包被中间盒断流；阿里云镜像站 Debian 路径限速 1KB/s 不可用）
- 基础镜像无 CA 证书时 apt 加 `-o Acquire::https::Verify-Peer=false`
- uv 用 `pip install -q uv`（python 基础镜像）或 `pip3 install --break-system-packages -q uv`（ubuntu 基础镜像）装——astral.sh 安装脚本要连 GitHub 下二进制，会死
- 每个镜像都要预装 `curl ca-certificates`（判卷脚本 test.sh 会 apt update + 装 curl + 装 uv）
- run_tb.sh 的多题参数已修：`-i 题1 -i 题2` 重复参数（不是逗号不是空格）

**已构建镜像**（9 个，docker images 里 alexgshaw/*:20251031）：adaptive-rejection-sampler、fix-git、prove-plus-comm、cobol-modernization、overfull-hbox、regex-log、sqlite-db-truncate、constraints-scheduling、polyglot-c-py、git-multibranch

**已知不可直接构建的题**：sanitize-git-repo / chess-best-move / 任何 setup.sh 里 git clone github 的题（fix-git 是特例：判卷只验文件 md5，已用本地重建等价仓库绕过，见该题 setup.sh 注释）

## 下次继续

1. **medium 继续铺量**：从剩余 50 题里再挑 5~8 题（先查 Dockerfile 有无 github 依赖再构建），目标把 medium 基准线铺到 15~20 题，画出 qwen4-max 能力地形图
2. **路线 B 准备**：两种败法（超时、结尾缺自查）正是自建 agent 可以针对性改进的点——时间感知提示 + 交卷前 checklist 机制。等 medium 样本够了就写 Harbor BaseAgent 适配器把自己的 agent 接进来对比

## 老黄历（已解决的坑，勿再踩）
- Docker Desktop 重启清 `~/.docker/cli-plugins/docker-compose.exe` → run_tb.sh 已内置自愈
- 中文 Windows 必须 PYTHONUTF8=1 → 脚本已固化
- LiteLLM 拉价格表失败的警告无害
- terminus-2 逐字打字写大文件极慢（144 行 R 写 18 分钟）→ 写代码量大的题天然劣势
