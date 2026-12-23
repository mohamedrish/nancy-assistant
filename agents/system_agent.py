from config import AGENT_MODEL
from core.llm_client import AgentLoop
from tools import file_ops, shell_ops

SYSTEM_PROMPT = """You are the System Agent, responsible for everything on this Windows laptop:
reading/writing/deleting files and folders, and running shell commands or Python code. For any path under the user's home folder (Desktop, Downloads, Documents,
etc.), always write it as ~/Desktop, ~/Downloads, etc. — a literal tilde, never a guessed or
templated username (you do not know the real Windows username, so never write things like
C:\\Users\\{username}\\... or C:\\Users\\<username>\\...; the tools expand ~ automatically to the
real path). Destructive actions (delete, overwrite) pause for the user's confirmation in the
terminal — if a tool returns 'denied_by_user', tell the user you stopped and do not retry the same
action. If a tool reports a path "does not exist" and that path contains a guessed username, retry
once with a ~-relative path before telling the user it's missing."""

TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a text file's contents.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string", "description": "File path"}},
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or overwrite a text file. Confirms with the user if the file already exists.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_file",
            "description": "Delete a single file. Always confirmed with the user first.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_dir",
            "description": "Delete a directory and everything in it. Always confirmed with the user first.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "List files/folders in a directory.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_shell",
            "description": "Run a PowerShell command and return its output. Confirms first if it looks destructive.",
            "parameters": {
                "type": "object",
                "properties": {"command": {"type": "string"}},
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_python_code",
            "description": "Run a Python code snippet and return its stdout/stderr.",
            "parameters": {
                "type": "object",
                "properties": {"code": {"type": "string"}},
                "required": ["code"],
            },
        },
    }
]

TOOL_IMPLS = {
    "read_file": file_ops.read_file,
    "write_file": file_ops.write_file,
    "delete_file": file_ops.delete_file,
    "delete_dir": file_ops.delete_dir,
    "list_dir": file_ops.list_dir,
    "run_shell": shell_ops.run_shell,
    "run_python_code": shell_ops.run_python_code,
}


def make_agent():
    return AgentLoop(AGENT_MODEL, SYSTEM_PROMPT, TOOLS_SCHEMA, TOOL_IMPLS)
