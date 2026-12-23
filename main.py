import sys

from agents.orchestrator import make_agent


def main():
    # Arabic text would crash printing on the default Windows console encoding.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("Local Multi-Agent Assistant — type 'exit' to quit.\n")
    orchestrator = make_agent()
    history = None
    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break
        if not user_input:
            continue
        if user_input.lower() in ("exit", "quit"):
            print("Goodbye.")
            break
        reply, history = orchestrator.run(user_input, history)
        print(f"\nAssistant: {reply}\n")


if __name__ == "__main__":
    main()
