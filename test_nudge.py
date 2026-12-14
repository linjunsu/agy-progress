"""用临时日志检查钩子的标准输入和输出。"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

HOOK = Path(__file__).parent / "源文件" / "hooks" / "silent_turn_nudge.py"
SILENT = {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "read"}]}
SPOKEN = {"type": "PLANNER_RESPONSE", "content": "正在核对配置。"}
REMINDER = {"type": "SYSTEM_MESSAGE", "content": "[进度提醒]"}


class ProgressTests(unittest.TestCase):
    def invoke(self, entries, **extra):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "transcript.jsonl"
            path.write_text("\n".join(map(json.dumps, entries)), encoding="utf-8")
            payload = {"transcriptPath": str(path), "invocationNum": 6, **extra}
            result = subprocess.run(
                [sys.executable, str(HOOK)],
                input=json.dumps(payload),
                text=True,
                capture_output=True,
                check=True,
                env={k: v for k, v in os.environ.items() if not k.startswith("AGY_SILENT_NUDGE_")},
            )
            return json.loads(result.stdout)

    def check_reminder(self, result):
        steps = result["injectSteps"]
        self.assertEqual(len(steps), 1)
        self.assertIn("[进度提醒]", steps[0]["systemMessage"]["systemMessage"])

    def test_opening(self):
        self.assertEqual(self.invoke([SILENT] * 3), {})
        self.check_reminder(self.invoke([SILENT] * 4))
        past = datetime.now().astimezone() - timedelta(seconds=15)
        start = {"type": "USER_INPUT", "created_at": past.isoformat()}
        self.check_reminder(self.invoke([start, SILENT, SILENT]))

    def test_after_progress(self):
        self.assertEqual(self.invoke([SPOKEN] + [SILENT] * 4), {})
        self.check_reminder(self.invoke([SPOKEN] + [SILENT] * 5))
        self.assertEqual(self.invoke([SILENT] * 5 + [SPOKEN]), {})

    def test_no_duplicate(self):
        self.assertEqual(self.invoke([REMINDER] + [SILENT] * 6), {})
        self.check_reminder(self.invoke([REMINDER, SPOKEN] + [SILENT] * 5))

    def test_skip_child_and_initial_call(self):
        entries = [SILENT] * 5
        self.assertEqual(self.invoke(entries, parentConversationId="parent"), {})
        self.assertEqual(self.invoke(entries, invocationNum=0), {})
        self.assertEqual(self.invoke([]), {})


if __name__ == "__main__":
    unittest.main()
