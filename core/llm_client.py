import json
import re

import ollama

# How long Ollama keeps the model loaded after a request.
KEEP_ALIVE = "30m"


def _to_plain(obj):
    """Normalize ollama's response objects (pydantic-ish) into plain dicts/lists."""
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    if isinstance(obj, dict):
        return obj
    return obj


class AgentLoop:
    """A minimal ReAct-style tool-calling loop against a local Ollama model."""

    def __init__(self, model, system_prompt, tools_schema, tool_impls, max_turns=8):
        self.model = model
        self.system_prompt = system_prompt
        self.tools_schema = tools_schema
        self.tool_impls = tool_impls
        self.max_turns = max_turns

    def run(self, user_message, history=None):
        # system_prompt may be a function, so it can include fresh details (like the time)
        # on every request.
        prompt = self.system_prompt() if callable(self.system_prompt) else self.system_prompt
        messages = list(history) if history else []
        if messages and messages[0].get("role") == "system":
            messages[0] = {"role": "system", "content": prompt}
        else:
            messages.insert(0, {"role": "system", "content": prompt})
        messages.append({"role": "user", "content": user_message})

        for _ in range(self.max_turns):
            response = ollama.chat(
                model=self.model,
                messages=messages,
                tools=self.tools_schema,
                # qwen3 otherwise writes thousands of words of hidden reasoning before every
                # step, which made simple requests take minutes.
                think=False,
                # Keep the model in GPU memory between requests instead of reloading it.
                keep_alive=KEEP_ALIVE,
            )
            msg = _to_plain(response.get("message") if isinstance(response, dict) else response.message)

            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                # Small models sometimes write a tool call out as text instead of making
                # it; run it as the call it was meant to be.
                tool_calls = self._calls_written_as_text(msg.get("content") or "")
                if tool_calls:
                    msg["content"] = ""
            messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": tool_calls})

            if not tool_calls:
                return msg.get("content", "") or "(no response)", messages

            for call in tool_calls:
                call = _to_plain(call)
                function = _to_plain(call.get("function", {}))
                name = function.get("name")
                raw_args = function.get("arguments", {})
                if isinstance(raw_args, str):
                    try:
                        args = json.loads(raw_args)
                    except json.JSONDecodeError:
                        args = {}
                else:
                    args = raw_args or {}

                impl = self.tool_impls.get(name)
                if impl is None:
                    result = f"Error: unknown tool '{name}'"
                else:
                    try:
                        result = impl(**args)
                    except TypeError as e:
                        result = f"Error: bad arguments for '{name}': {e}"
                    except Exception as e:
                        result = f"Error running '{name}': {e}"

                print(f"  [tool] {self.model} called {name}({args}) -> {str(result)[:200]}")
                messages.append({"role": "tool", "content": str(result)})

        return "(stopped: reached max tool-call turns without a final answer)", messages

    def _calls_written_as_text(self, text):
        """Find calls like dispatch_system_agent("Pause the music.") in a text reply,
        for tools that take a single argument."""
        calls = []
        for tool in self.tools_schema:
            fn = tool["function"]
            params = list(fn["parameters"].get("properties", {}))
            if len(params) != 1:
                continue
            for m in re.finditer(re.escape(fn["name"]) + r"""\(\s*(?:\w+\s*=\s*)?(["'])(.+?)\1\s*\)""", text, re.S):
                calls.append({"function": {"name": fn["name"], "arguments": {params[0]: m.group(2)}}})
        return calls
