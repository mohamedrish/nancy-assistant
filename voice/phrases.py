"""Recognising short spoken answers (yes / no / "you can go") in English and Arabic."""

import re

_DIACRITICS = re.compile(r"[ً-ْـ]")


def simplify(text: str) -> str:
    """Lower-case, and fold Arabic spelling variants so one pattern matches them all."""
    text = _DIACRITICS.sub("", text.lower())
    for src, dst in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ى", "ي"), ("ة", "ه")):
        text = text.replace(src, dst)
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s']", " ", text)).strip()


_NO = re.compile(
    r"\b(no|nope|nah|don'?t|do not|stop|cancel|wait|never|negative|hold on|"
    r"لا|لاء|مش|ما تبعتيش|متبعتيش|استني|الغي|بلاش|وقفي)\b"
)
_YES = re.compile(
    r"\b(yes|yeah|yep|yup|sure|ok|okay|go ahead|do it|send it|call (him|her|them)|"
    r"confirm(ed)?|correct|affirmative|please do|go for it|"
    r"ايوه|ايوا|اه|نعم|تمام|ماشي|اوكي|موافق|ابعتي|ابعتيها|اتصلي|اكيد|صح)\b"
)


def is_yes(answer: str) -> bool:
    """Approve only on a clear yes. Any "no"-type word wins, and silence or anything
    unclear counts as no — sending a message or deleting a file shouldn't happen on
    a guess."""
    text = simplify(answer)
    if _NO.search(text):
        return False
    return bool(_YES.search(text))


# Said in a short sentence, these mean "we're done".
_DISMISS = re.compile(
    r"\b(that'?s all|that is all|that'?s it|that will be all|you can go|you may go|"
    r"go to sleep|good ?bye|bye( bye)?|nothing else|no thanks|no thank you|i'?m done|"
    r"we'?re done|dismissed|go away|see you( later)?|good night|"
    r"خلاص|مع السلامه|سلام|روحي|امشي|كفايه|باي|تصبحي علي خير|مش عايز حاجه|مش عايزه حاجه)\b"
)
# On their own (nothing else said), a thank-you also ends the conversation.
_THANKS_ONLY = re.compile(
    r"^(ok(ay)? )?(thanks|thank you|thanks a lot|thanks so much|thank you so much|thank you very much|شكرا|شكرا جزيلا|متشكر|متشكره)"
    r"( nancy| يا نانسي)?$"
)


def is_dismissal(text: str) -> bool:
    """True if the user is telling Nancy she can go."""
    t = simplify(text)
    if _THANKS_ONLY.match(t):
        return True
    # Only short sentences: "send Mom a message saying goodbye" is a request.
    return len(t.split()) <= 7 and bool(_DISMISS.search(t))


_TO_SILENT = re.compile(
    r"\b(silent mode|text mode|quiet mode|silence mode|be quiet|stop talking|don'?t talk|"
    r"no talking|without (talking|speaking)|"
    r"اسكتي|اسكت|الوضع الصامت|وضع الصامت|صامت|متتكلميش|ما تتكلميش|بلاش كلام|كتابه بس)\b"
)
_TO_VOICE = re.compile(
    r"\b(voice mode|talk mode|speaking mode|talk to me|speak to me|you can talk|start talking|"
    r"اتكلمي|وضع الصوت|الوضع الصوتي|كلميني|ردي عليا بالصوت)\b"
)


def mode_switch(text: str):
    """"silent" or "voice" if the user is asking to switch modes, else None."""
    t = simplify(text)
    if len(t.split()) > 7:
        return None
    if _TO_SILENT.search(t):
        return "silent"
    if _TO_VOICE.search(t):
        return "voice"
    return None
