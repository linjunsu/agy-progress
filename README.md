# Antigravity 边做边报

当工具调用都折叠起来，屏幕安静了半天，很难看出任务卡住了，还是正在跑。我的办法是让助手在有进展时说一句，接着干活。

![Antigravity 提醒后的对话示意](preview.svg)

## 它什么时候开口

[中文规则](源文件/规则片段_边做边报.md)约定进度怎么说。[Python 钩子](源文件/hooks/silent_turn_nudge.py)在下一次模型调用前检查本地会话记录，静默达到阈值才提醒模型。

| 当前情况 | 默认行为 |
| --- | --- |
| 刚开始，尚未说话 | 连续静默 2 轮且已过 12 秒，或连续静默 4 轮时提醒 |
| 已经汇报过进展 | 再次静默调用工具 5 轮，或静默调用工具且距上次发言满 60 秒时提醒 |
| 同一段静默已经提醒过 | 默认不重复提醒 |
| 首次调用或识别为子会话 | 跳过 |

提醒由 `PreInvocation` 触发。单条命令一直没结束、没有下一次模型调用时，钩子不会定时发消息。最终是否说话由模型决定。

## 三步接入

1. 把[规则片段](源文件/规则片段_边做边报.md)合并到 `~/.gemini/AGENTS.md`。
2. 把[脚本](源文件/hooks/silent_turn_nudge.py)复制到 `~/.gemini/config/hooks/silent_turn_nudge.py`。
3. 将 [hooks.json](源文件/hooks.json) 中的 `silent-turn-nudge` 合并到 `~/.gemini/config/hooks.json`，保留已有配置。按[完整配置说明](配置说明.md)确认 Python 和脚本路径，开新会话验证。

脚本只依赖 Python 标准库。它在本地读取会话日志的首行和尾部，输出空对象或一条固定提醒，不把日志内容发到外部服务。要停用钩子，将对应的 `enabled` 设为 `false`。如果还要恢复原来的回复习惯，移除添加的规则片段。

## 用模拟会话验证

在仓库根目录运行 `python -B -m unittest -v`。测试用临时日志检查开场、中途、重复提醒和子会话，无需启动 Antigravity。安装了 uv 和 PowerShell 7 后，运行 `pwsh -File ./verify.ps1` 可一并执行 Ruff 检查。

配置示例来自 Windows 11、Antigravity App 2.39.0、agy CLI 1.5.28、Python 3.12。不同版本的菜单和日志字段可能有差异。

[调整提醒频率](配置说明.md#可调阈值) · [验证方法](配置说明.md#验证方法) · [MITNC-1.0 许可证](LICENSE)
