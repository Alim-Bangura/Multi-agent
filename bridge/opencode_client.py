
import os
import json
import asyncio
import signal


MODEL = "opencode/flint-40b-free"

AGENTS = {
    "Riley": {
        "workspace": "/workspaces/agent-developer",
        "session": "ses_dd01731b8ffeJAxuOZPD1iJ6iD",
        "role": "Developer"
    },
    "Jerry": {
        "workspace": "/workspaces/agent-reviewer",
        "session": "ses_dd0189df3ffend7y3GlQEg8148",
        "role": "Reviewer"
    }
}


async def ask_agent(agent_name, prompt):
    agent = AGENTS[agent_name]

    # Pass only necessary environment variables.
    allowed_variables = {
        "PATH", "HOME", "USER", "LOGNAME",
        "LANG", "LC_ALL", "TERM", "TMPDIR",
        "XDG_CONFIG_HOME", "XDG_DATA_HOME",
        "XDG_CACHE_HOME"
    }

    env = {
        key: value
        for key, value in os.environ.items()
        if key in allowed_variables
    }

    process = await asyncio.create_subprocess_exec(
        "opencode",
        "run",
        "--pure",
        "--model", MODEL,
        "--session", agent["session"],
        "--format", "json",
        "--",
        prompt,
        cwd=agent["workspace"],
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        start_new_session=True
    )

    try:
        stdout, stderr = await asyncio.wait_for(
            process.communicate(),
            timeout=180
        )

    except asyncio.TimeoutError:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

        await process.communicate()
        return "Error: Agent execution timed out."

    if process.returncode != 0:
        return "Error: OpenCode execution failed."

    responses = []

    for line in stdout.decode(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue

        if event.get("type") == "error":
            return "Error: OpenCode reported an execution error."

        if event.get("type") == "text":
            text = event.get("part", {}).get("text", "")

            if text:
                responses.append(text)

    if not responses:
        return "Error: No response received from OpenCode."

    return "\n".join(responses)
