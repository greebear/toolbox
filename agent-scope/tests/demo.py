"""生成用于交互验收的虚构会话；只在新建临时目录使用。"""

import json
import sys
from pathlib import Path

base = Path(sys.argv[1]) / ".codex/sessions"
base.mkdir(parents=True)
events = [
    dict(
        type="CommandExecution",
        id="call-01",
        command=["OrderCLI query"],
        duration={"secs": 1, "nanos": 67000000},
        exit_code=0,
        aggregated_output="HTTP 401",
    ),
    dict(type="AgentMessage", content=[dict(type="Text", text="OrderCLI 认证失败，已改用备用工具")]),
    dict(
        type="CommandExecution",
        id="call-02",
        command=["BackupCLI query"],
        duration={"secs": 0, "nanos": 820000000},
        exit_code=0,
        aggregated_output='{"success":true}',
    ),
]
with (base / "rollout-demo.jsonl").open("x") as f:
    print(json.dumps({"payload": {"type": "task_started", "turn_id": "first"}}), file=f)
    for item in events:
        print(json.dumps({"payload": {"type": "item_completed", "item": item}}), file=f)
