"""Harbor 自定义 Agent 适配器：把 personal-agent 接进 Terminal-Bench 考场（路线 B）。

架构：宿主机当大脑，容器当手脚。
- agent 的主循环（思考→调工具→观察）在宿主机原样运行（复用 agent.core.Agent）
- 四个工具（shell/read_file/write_file/list_dir）通过 environment.exec 远程伸进容器
- write_file 走 base64 传输：一次命令写完整个文件，根治 terminus-2"逐字打字"的慢病

原装基线约定（与 terminus-2 公平对照）：
- 同一个模型（qwen4-max，走项目 .env 的配置）
- 不加载宿主机的技能库/记忆（那是周报业务的，对考题是噪音）
- 复盘员、人工批准门在考场上关闭（考试没有人类在场）
- 上下文压缩保留（那是 agent 的原生设计）
"""
import asyncio
import base64
import json
import shlex
import sys
import threading
from pathlib import Path

# 让 harbor 进程能 import 项目根下的 agent 包（本文件在 bench/myagent/ 下）
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harbor.agents.base import BaseAgent
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

BENCH_SYSTEM_PROMPT = """你是一个自主终端智能体，正在一个 Linux 容器里完成一项任务。

## 环境
- 你在容器外思考，通过工具操作容器内部：shell 执行命令、read_file 读文件、
  write_file 写文件（整文件一次写入，无需分段）、list_dir 列目录。
- 先用 shell 执行 pwd 确认任务的工作目录；之后所有文件操作都基于实际勘察到的位置，
  不要凭猜测假设路径。文件操作支持绝对路径。

## 行为准则
1. 先勘察现场（列目录、读关键文件），理解任务要求后再动手。
2. 每完成一个阶段就验证：编译要过、程序要跑、输出要对。
3. 任务说的是什么最终状态，就精确交付什么最终状态——不多不少。
4. 时间有限（约 30 分钟）：先求正确完成，再求优雅。不要无限度探索边界情况。
5. 完成前最后检查一遍任务描述，确认最终状态完全吻合再宣布完成。
"""

# 考场版工具集：比宿主机版少了 use_skill/draft_skill（考场无技能库）
def _fn(name, desc, props, required):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {"type": "object", "properties": props, "required": required},
        },
    }

BENCH_TOOL_SCHEMA = [
    _fn("shell", "在容器内执行 shell 命令", {
        "command": {"type": "string", "description": "要执行的命令"},
        "reason": {"type": "string", "description": "必填。简要说明这条命令做什么、为什么做。"},
    }, ["command", "reason"]),
    _fn("read_file", "读取容器内文件内容（前 8000 字符）", {
        "path": {"type": "string", "description": "容器内路径，建议绝对路径"},
    }, ["path"]),
    _fn("write_file", "向容器内写入整个文件（一次写完，自动创建目录）", {
        "path": {"type": "string", "description": "容器内路径，建议绝对路径"},
        "content": {"type": "string", "description": "完整文件内容"},
        "reason": {"type": "string", "description": "必填。简要说明写什么、为什么写。"},
    }, ["path", "content", "reason"]),
    _fn("list_dir", "列出容器内目录内容", {
        "path": {"type": "string", "description": "默认当前工作目录"},
    }, []),
]


class PersonalAgent(BaseAgent):
    """personal-agent 的考场形态。"""

    @staticmethod
    def name() -> str:
        return "personal-agent"

    def version(self) -> str | None:
        return "0.1.0"

    async def setup(self, environment: BaseEnvironment) -> None:
        r = await environment.exec("echo bench-ready")
        if r.return_code != 0:
            raise RuntimeError(f"容器自检失败: {r.stderr}")

    async def run(
        self,
        instruction: str,
        environment: BaseEnvironment,
        context: AgentContext,
    ) -> None:
        # environment.exec 是异步的，而 agent 主循环是同步的——
        # 开一个专职事件循环线程，同步侧用 run_coroutine_threadsafe 桥接
        exec_loop = asyncio.new_event_loop()
        loop_thread = threading.Thread(target=exec_loop.run_forever, daemon=True)
        loop_thread.start()
        cancelled = threading.Event()  # 收卷信号：考场关闭后，工具一律拒绝服务

        def exec_sync(command: str, timeout: int = 120) -> str:
            if cancelled.is_set():
                return "（考试已收卷，工具通道已关闭，请停止操作）"
            fut = asyncio.run_coroutine_threadsafe(
                environment.exec(command, timeout_sec=timeout), exec_loop
            )
            try:
                r = fut.result(timeout + 60)
            except Exception as e:
                return f"EXEC_ERROR {type(e).__name__}: {e}"
            out = ((r.stdout or "") + (r.stderr or "")).strip()
            if r.return_code != 0:
                out += f"\n[exit={r.return_code}]"
            return out[:6000] or "(无输出)"

        # ---- 远程工具实现 ----
        def r_shell(a):
            return exec_sync(a["command"], timeout=int(a.get("timeout", 120)))

        def r_read(a):
            return exec_sync(f"cat -- {shlex.quote(a['path'])}")

        def r_write(a):
            b64 = base64.b64encode(a["content"].encode("utf-8")).decode("ascii")
            p = shlex.quote(a["path"])
            return exec_sync(f"mkdir -p \"$(dirname -- {p})\" && echo {b64} | base64 -d > {p} && echo 写入成功")

        def r_list(a):
            return exec_sync(f"ls -la {shlex.quote(a.get('path') or '.')}")

        def remote_dispatch(name, args):
            impl = {"shell": r_shell, "read_file": r_read,
                    "write_file": r_write, "list_dir": r_list}.get(name)
            if not impl:
                return f"未知工具: {name}"
            try:
                return impl(args)
            except Exception as e:
                return f"工具 {name} 执行出错: {type(e).__name__}: {e}"

        # ---- 装配原装 Agent（主循环原样复用，只换工具后端和场景设定）----
        from agent.core import Agent
        from agent import tools as agent_tools

        old_dispatch = agent_tools.dispatch
        old_schema = agent_tools.TOOL_SCHEMA
        agent_tools.dispatch = remote_dispatch
        agent_tools.TOOL_SCHEMA = BENCH_TOOL_SCHEMA
        agent_tools.ask_approval = lambda prompt: True  # 考场无人类，自动放行
        try:
            agent = Agent(review_interval=10**9)  # 考场上不触发复盘员
            agent.messages[0]["content"] = BENCH_SYSTEM_PROMPT
            self.logger.info("personal-agent 开考，题面 %d 字符", len(instruction))
            await asyncio.to_thread(agent.chat, instruction)
        finally:
            # 收卷（正常结束或 harbor 超时强收）：
            # 1. 关工具通道，幽灵调用一律吃到"已收卷"
            # 2. 通知主循环中止（core._loop 每轮开头检查 _stop_requested）
            # 双保险，杜绝幽灵线程在后续考场里继续动作
            cancelled.set()
            try:
                agent._stop_requested = True
            except Exception:
                pass
            agent_tools.dispatch = old_dispatch
            agent_tools.TOOL_SCHEMA = old_schema
            exec_loop.call_soon_threadsafe(exec_loop.stop)

        # 回填 token 用量，便于和 terminus-2 对齐比较
        context.n_input_tokens = agent.usage.prompt_tokens
        context.n_output_tokens = agent.usage.completion_tokens
        context.metadata = {"local_trajectory": str(agent.traj.path)}
