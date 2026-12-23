from voice.phrases import is_yes  # noqa: F401  (also imported from here)


def make_voice_confirm(hud, speak, record, transcribe):
    """Build a guardrails confirm handler that asks (out loud in voice mode) and listens
    for a spoken yes/no. The HUD shows the question plus the detail (full path / number /
    command). speak(text) should handle the HUD state and stay silent in silent mode."""

    def ask(question: str, detail: str | None) -> bool:
        print(f"[confirm] {question}" + (f"  ({detail})" if detail else ""))
        hud.show()
        hud.set_caption(f"{question}\n{detail}" if detail else question)
        speak(question)  # silent mode: does nothing, the HUD caption asks instead

        hud.set_state("confirm")
        audio = record(no_speech_timeout=6.0, on_level=hud.set_amplitude)
        hud.set_state("thinking")
        answer = transcribe(audio)
        approved = is_yes(answer)
        print(f"[confirm] heard {answer!r} -> {'approved' if approved else 'denied'}")

        hud.set_caption("")
        if not approved:
            hud.add_line("nancy", "Okay, I won't.")
        speak("Okay." if approved else "Okay, I won't.")
        hud.set_state("thinking")
        return approved

    return ask
