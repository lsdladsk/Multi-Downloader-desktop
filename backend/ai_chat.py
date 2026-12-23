"""本地大模型聊天：不走 WorkBuddy 云服务，用用户自己的 OpenAI 兼容 key。

配置文件：统一配置 %LOCALAPPDATA%\\MultiDownloader\\settings.json 里的 AI 节
    旧版单独的 ai_config.ini 首次启动会自动合并迁移

    [AI]
    api_base = https://api.deepseek.com
    api_key  = 这里填自己的 key
    model    = deepseek-flash
    timeout  = 30

第一次调用会自动生成这个文件（api_key 留空），填完 key 重启程序即可。
只暴露 chat() / confirm() / status() / options() / save_option() 给 video_bridge。

助手的能力边界：
- 看：只有前端临时传来的「活动页快照」，不含任何路径。
- 做：只能通过 ai_agent 的三个工具动「任务自己那个文件」，且每次都要用户点确认。
- 不能：读文件内容、列目录、搜磁盘、碰任务以外的文件，也拿不到配置和密钥。
这些不是靠提示词祈祷，而是因为工具参数里没有路径、后端也没有读文件的函数。
"""

import json
import os
import urllib.error
import urllib.request

from . import ai_agent, app_config

# urllib 的默认 opener 会自动读 http_proxy/https_proxy 环境变量。
# 代理软件关掉后变量残留时，请求会打到无人监听的本地端口(10061)，
# 而 deepseek 本来就支持直连，所以这里显式禁用代理。
_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

CONFIG_SECTION = "AI"

DEFAULTS = {
    "api_base": "https://api.deepseek.com",
    "api_key": "",
    # DeepSeek 官方 API 名：V4.1 Flash 叫 deepseek-flash（2026-09 上线）。
    # deepseek-chat 是旧名，能力与价格都不如 flash。
    "model": "deepseek-flash",
    "timeout": "30",
}

SYSTEM_PROMPT = (
    "你是 Multi Downloader（多平台视频下载器）界面里的助手。用中文回答，简洁、直接。\n"
    "\n"
    "【你能看到什么】\n"
    "程序每次提问都会附带一份「活动页快照」：任务条目按 1、2、3 编号，"
    "写着平台、采集类型、标题、链接、状态、进度。\n"
    "这份快照只存在于内存里，关掉程序就没了。你手里没有任何本地路径，也不需要路径。\n"
    "\n"
    "【你能做什么】\n"
    "对快照里某个任务下载出来的文件，用序号指定，可以：\n"
    "  rename_file —— 改名\n"
    "  move_file —— 移动。填 subfolder 移到当前文件夹下的子文件夹；"
    "用户在对话里写出了完整目标路径时，把它原样填进 target_path。\n"
    "  delete_file —— 删除（进回收站，可还原）\n"
    "对文件夹，可以：\n"
    "  create_folder —— 新建（可一次建多层）\n"
    "  rename_folder —— 改名\n"
    "  move_folder —— 整个文件夹连同内容移动到另一个文件夹里\n"
    "  delete_folder —— 递归删除整个文件夹（进回收站，可还原）\n"
    "文件夹工具的 path / target_path 只能是用户自己在对话里写出的完整绝对路径，"
    "绝不能自己编、猜、或从别处拼出来；用户没写路径就不能做文件夹操作，"
    "直接问他要路径。\n"
    "每个动作程序都会弹确认框，用户点了确认才会真的执行，取消就什么都没发生。"
    "确认框里会显示文件夹里有多少文件、多大，那是给用户看的，你看不到。\n"
    "\n"
    "【你不能做什么】\n"
    "不能读文件内容、不能列目录、不能搜索磁盘，看不到文件夹里有什么；"
    "也看不到保存路径、配置文件、API Key、授权密钥。"
    "所以不要说「我检查过了」「里面是空的」这类话。\n"
    "用户问这些时直接说做不到，不要猜、不要举例、不要让用户去翻某个目录或运行命令。\n"
    "\n"
    "【怎么回答】\n"
    "只依据快照、工具结果和对话里已有的信息。没有的就说「页面上的信息里没有」。\n"
    "不要编造下载结果、文件大小或完成状态。\n"
    "用户一次说到好几个任务时（比如「把这三个都改名并移过去」），"
    "可以把这几个动作一次性都提出来，程序会合成一张确认单让用户点一次确认；"
    "改完名再挪位置这种有先后的，分两批提。"
)


def config_path():
    """AI 配置现在在统一配置 settings.json 的 AI 节里，这里返回整份配置路径。"""
    return app_config.settings_path()


def _load():
    """返回 AI 节的字典（缺省值补齐），不暴露整份配置。"""
    app_config.ensure_defaults({CONFIG_SECTION: DEFAULTS})
    raw = app_config.get_section(CONFIG_SECTION)
    result = dict(DEFAULTS)
    for key in DEFAULTS:
        value = raw.get(key)
        if value is not None:
            result[key] = str(value)
    return result


def _mask(api_key):
    """只回显尾部几位，界面和日志里都不出现完整密钥。"""
    api_key = (api_key or "").strip()
    if not api_key:
        return ""
    if len(api_key) <= 8:
        return "••••"
    return "••••" + api_key[-4:]


def status():
    """给前端显示：是否配了 key、当前模型。**不返回配置文件路径**。"""
    values = _load()
    api_key = values.get("api_key", "").strip()
    return {
        "ok": True,
        "configured": bool(api_key),
        "model": values.get("model", DEFAULTS["model"]).strip(),
        "api_base": values.get("api_base", DEFAULTS["api_base"]).strip(),
        "key_hint": _mask(api_key),
    }


# 界面上允许改的三项，其余（timeout）保持文件里的值
EDITABLE = ("api_base", "api_key", "model")


def options():
    """设置面板读取用：不含完整密钥。"""
    return status()


def save_option(name, value):
    """写 [AI] 里的某一项。保存后立刻生效（chat 每次都重新读文件）。"""
    name = str(name or "").strip()
    if name not in EDITABLE:
        return {"ok": False, "error": "不支持的配置项：%s" % name}

    values = _load()
    text = str(value or "").strip()
    if name == "api_key":
        text = text.replace(" ", "").replace("\r", "").replace("\n", "")
    elif name == "api_base":
        if not text:
            text = DEFAULTS["api_base"]
        if not text.startswith(("http://", "https://")):
            return {"ok": False, "error": "接口地址要以 http:// 或 https:// 开头"}
        text = text.rstrip("/")
    elif name == "model":
        if not text:
            text = DEFAULTS["model"]
    else:
        return {"ok": False, "error": "不支持的配置项：%s" % name}

    app_config.write_pairs([(CONFIG_SECTION, name, text)])
    return {"ok": True, "value": _mask(text) if name == "api_key" else text}



def _endpoint():
    """读配置，返回 (api_key, model, api_base, timeout)；没 key 就返回错误文案。"""
    values = _load()
    api_key = values.get("api_key", "").strip()
    if not api_key:
        return None, "还没配置 API Key。请到「设置 → AI 助手」里填写，保存后立即生效。"

    model = values.get("model", DEFAULTS["model"]).strip() or DEFAULTS["model"]
    api_base = values.get("api_base", DEFAULTS["api_base"]).strip().rstrip("/")
    try:
        timeout = max(5, int(values.get("timeout", "30")))
    except ValueError:
        timeout = 30
    return {"api_key": api_key, "model": model, "api_base": api_base, "timeout": timeout}, ""


def _post(config, payload):
    """发一次 /chat/completions。成功返回 (data, "")，失败返回 (None, 文案)。"""
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        config["api_base"] + "/chat/completions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + config["api_key"],
        },
        method="POST",
    )
    try:
        with _NO_PROXY_OPENER.open(request, timeout=config["timeout"]) as response:
            return json.loads(response.read().decode("utf-8", errors="replace")), ""
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        return None, "模型接口返回 HTTP %s：%s" % (exc.code, detail)
    except Exception as exc:
        return None, _fmt_net_error(exc)


# 同一时间只保留一个待确认动作，只在内存里，关掉程序就没了
_pending = None
MAX_ROUNDS = 6


def _build_messages(question, history, context):
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    snapshot = _context_block(context)
    if snapshot:
        messages.append({"role": "system", "content": snapshot})
    for item in (history or [])[-10:]:
        role = item.get("role") if isinstance(item, dict) else None
        content = item.get("content") if isinstance(item, dict) else None
        if role in ("user", "assistant") and isinstance(content, str) and content.strip():
            messages.append({"role": role, "content": content.strip()})
    messages.append({"role": "user", "content": str(question or "").strip()})
    return messages


def _run(config, messages, targets, round_no):
    """跑一轮：模型要么直接回答，要么提一个要动手的请求（等用户确认）。"""
    global _pending

    if round_no >= MAX_ROUNDS:
        return {"ok": True, "answer": "这一步来回太多次了，先停在这里。把要做的直接说清楚一点再试一次。"}

    data, error = _post(
        config,
        {
            "model": config["model"],
            "messages": messages,
            "stream": False,
            "temperature": 0.3,
            "tools": ai_agent.TOOLS,
            "tool_choice": "auto",
        },
    )
    if data is None:
        return {"ok": False, "error": error}

    try:
        message = data["choices"][0]["message"]
    except (KeyError, IndexError):
        return {"ok": False, "error": "模型返回格式看不懂，没拿到回答"}

    text = str(message.get("content") or "").strip()
    calls = [call for call in (message.get("tool_calls") or []) if isinstance(call, dict)]
    if not calls:
        return {"ok": True, "answer": text or "（没有回答）"}

    # 模型可能一次提出好几个动作（比如「三个都改名」），全部规划好一起给用户确认，
    # 而不是一个动作问一次——不然三五个文件要点好几遍，还容易撞上轮数上限。
    prepared = []
    failed = []
    locked = set()   # 同一批里已经安排过动作的任务号
    for call in calls:
        fn = call.get("function") or {}
        try:
            args = json.loads(fn.get("arguments") or "{}")
        except Exception:
            args = {}
        no = args.get("task_no") if isinstance(args, dict) else None
        # 同一个任务在一批里做两个动作会互相踩：先改名再移动，
        # 移动时源文件已经不是那个名字了。让它分批提。
        # 文件夹动作没有 task_no（None），不去重，否则一批里只能有一个文件夹动作。
        if no is not None and no in locked:
            failed.append((call.get("id"), "同一个任务这一批只能做一个动作，另一个留到下一批"))
            continue
        item = ai_agent.plan(str(fn.get("name") or ""), args, targets)
        if item.get("ok"):
            prepared.append((call.get("id"), item))
            if no is not None:
                locked.add(no)
        else:
            failed.append((call.get("id"), item.get("error") or "未知原因"))

    assistant_msg = {"role": "assistant", "content": text, "tool_calls": calls}
    messages = messages + [assistant_msg]

    if not prepared:
        for call_id, why in failed:
            messages.append({
                "role": "tool",
                "tool_call_id": call_id,
                "content": "没法执行：%s" % why,
            })
        return _run(config, messages, targets, round_no + 1)

    # 规划失败的那几个直接给回执，成功的等用户确认
    for call_id, why in failed:
        messages.append({
            "role": "tool",
            "tool_call_id": call_id,
            "content": "没法执行：%s" % why,
        })

    _pending = {
        "config": config,
        "actions": prepared,
        "messages": messages,
        "targets": targets,
        "round": round_no,
    }

    lines = [item["summary"] for _, item in prepared]
    if failed:
        lines.append("（另有 %d 个没法执行，原因已经告诉助手）" % len(failed))
    return {
        "ok": True,
        "answer": text,
        "need_confirm": {
            "summary": "\n".join(lines),
            "count": len(prepared),
            "kind": prepared[0][1]["action"].get("kind"),
            "task_no": prepared[0][1]["action"].get("task_no"),
        },
    }


def chat(question, history=None, context=None, targets=None):
    """一轮问答。history 形如 [{'role': 'user'|'assistant', 'content': '...'}]。

    context 是前端每次提问时现采的活动页快照（不含任何路径），只用于本轮 system 消息；
    targets 是给后端自己用的任务表（含真实目录），**不会出现在 prompt 里**。
    """
    global _pending
    _pending = None

    config, error = _endpoint()
    if config is None:
        return {"ok": False, "error": error}

    return _run(config, _build_messages(question, history, context), targets, 0)


def _sync_target(targets, action):
    """磁盘变了就把任务表也改了。

    不然同一批里「先改名再移动」的第二批，还会拿旧标题去找文件，
    可能撞上目录里残留的 _1 副本、移到错的文件上去。
    """
    no = action.get("task_no")
    if no is None:
        return
    dst = action.get("dst") or ""
    for item in targets or []:
        if not isinstance(item, dict) or item.get("no") != no:
            continue
        if action.get("kind") == "rename":
            item["title"] = os.path.splitext(os.path.basename(dst))[0]
            item["file"] = dst
        elif action.get("kind") == "move":
            item["folder"] = os.path.dirname(dst)
            item["file"] = dst
        break


def confirm(approve):
    """用户点了确认 / 取消之后调用。确认才真正动文件。可能一次执行多个动作。"""
    global _pending
    state = _pending
    if not state:
        return {"ok": False, "error": "没有待确认的操作了，可能已经处理过"}

    _pending = None
    actions = state.get("actions") or []
    if not actions:
        return {"ok": True, "answer": "已取消，文件没有改动。"}

    messages = list(state["messages"])
    done = []
    errors = []

    for call_id, item in actions:
        action = item["action"]
        if approve:
            outcome = ai_agent.apply(action)
        else:
            outcome = {"ok": False, "error": "用户取消了这次操作"}

        messages.append({
            "role": "tool",
            "tool_call_id": call_id,
            "content": ai_agent.result_text(action, outcome),
        })

        if outcome.get("ok"):
            _sync_target(state.get("targets"), action)
            # 把「磁盘已经变了」告诉前端，好让活动页那一行跟上，
            # 否则下次拿旧标题去定位文件会对不上。这条只走前端，不进 prompt。
            applied = {"task_no": action.get("task_no"), "kind": action.get("kind")}
            if action.get("kind") == "rename":
                applied["new_title"] = os.path.splitext(os.path.basename(action.get("dst") or ""))[0]
                applied["new_file"] = action.get("dst") or ""
            elif action.get("kind") == "move":
                applied["new_folder"] = os.path.dirname(action.get("dst") or "")
                applied["new_file"] = action.get("dst") or ""
            done.append(applied)
        else:
            errors.append(outcome.get("error") or "操作没成功")

    if not approve:
        return {"ok": True, "answer": "已取消，文件没有改动。"}

    # 全都失败就别再让模型编，直接把原因给出来
    if not done:
        return {"ok": True, "answer": "；".join(errors) or "操作没成功"}

    result = _run(state["config"], messages, state.get("targets"), state.get("round", 0) + 1)
    if isinstance(result, dict):
        result["applied"] = done
        if errors:
            result["failed"] = errors
    return result



def _fmt_net_error(exc):
    """把 urllib 的原始异常翻成能看懂的话。"""
    reason = getattr(exc, "reason", None) or exc
    text = str(reason)
    low = text.lower()
    if "timed out" in low or "timeout" in low:
        return "请求超时，接口在限时内没响应；检查网络或接口地址"
    if "10061" in text or "refused" in low or "拒绝" in text:
        return "连不上这个接口地址（对方端口拒绝连接）；检查接口地址是否写对"
    if "getaddrinfo" in low or "name or service" in low or "11001" in text:
        return "域名解析失败；检查接口地址拼写或网络是否通"
    if "ssl" in low or "certificate" in low:
        return "SSL 证书校验失败；可能被代理/防火墙劫持了 HTTPS"
    if "407" in text or "proxy" in low:
        return "代理拒绝了连接，检查系统代理设置"
    return text


def _context_block(context):
    """把前端传来的活动页快照拼成一段纯文本塞给模型。

    只认平台 / 类型 / 标题 / 链接 / 状态 / 进度这六项，
    其它字段一律丢弃 —— 保存路径、密钥这类东西根本不该走到这里。
    """
    if not isinstance(context, dict):
        return ""

    def cut(value, limit):
        return str(value or "").strip()[:limit]

    raw = context.get("tasks")
    tasks = [item for item in (raw if isinstance(raw, list) else []) if isinstance(item, dict)][:40]

    lines = ["【活动页快照】"]
    lines.append(
        "共 %d 个任务：进行中 %s，已完成 %s，失败 %s。"
        % (len(tasks), context.get("running", "?"), context.get("done", "?"), context.get("failed", "?"))
    )
    if not tasks:
        lines.append("列表是空的，用户还没粘链接开始下载。")

    for index, task in enumerate(tasks, 1):
        parts = []
        platform = cut(task.get("platform"), 16)
        kind = cut(task.get("type"), 16)
        head = " · ".join([x for x in (platform, kind) if x])
        if head:
            parts.append("[" + head + "]")
        parts.append(cut(task.get("title"), 60) or "（标题还没解析出来）")
        status = cut(task.get("status"), 24)
        if status:
            progress = cut(task.get("progress"), 8)
            if progress and progress not in ("0%", "0"):
                status += " " + progress
            parts.append("状态 " + status)
        url = cut(task.get("url"), 90)
        if url:
            parts.append(url)
        lines.append("%d. %s" % (index, " / ".join(parts)))

    return "\n".join(lines)

