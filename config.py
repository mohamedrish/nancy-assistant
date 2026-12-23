import os
from dotenv import load_dotenv

load_dotenv()

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
ORCHESTRATOR_MODEL = os.getenv("ORCHESTRATOR_MODEL", "qwen3:8b")
AGENT_MODEL = os.getenv("AGENT_MODEL", "qwen3:8b")

# Speech-to-text model for your requests (understands English and Arabic). Bigger is
# more accurate but slower: "small" < "medium" < "large-v3-turbo".
STT_MODEL = os.getenv("STT_MODEL", "large-v3-turbo")
# "auto" = GPU if it works, otherwise CPU. Set to "cpu" to keep the GPU free.
STT_DEVICE = os.getenv("STT_DEVICE", "auto")
# After answering, Nancy keeps listening until you tell her she can go. As a safety net
# she also goes back to sleep after this many seconds of silence (0 = never).
NANCY_IDLE_SECONDS = float(os.getenv("NANCY_IDLE_SECONDS", "300"))
# Mode Nancy starts in the very first time: "voice" (she talks) or "silent" (text only).
# After that she remembers whichever mode you last switched to.
NANCY_MODE = os.getenv("NANCY_MODE", "voice")

# Vision: the webcam to use (0 = the laptop's normal webcam) and the local model that looks
# at photos.
CAMERA_INDEX = int(os.getenv("CAMERA_INDEX", "0"))
VISION_MODEL = os.getenv("VISION_MODEL", "qwen2.5vl:3b")
# Run the vision model on the processor (slower, ~27 s a look) so it never pushes Nancy's
# main model off the GPU; off by default (~18 s a look on the GPU).
VISION_ON_CPU = os.getenv("VISION_ON_CPU", "0") == "1"

EMAIL_ADDRESS = os.getenv("EMAIL_ADDRESS", "")
EMAIL_APP_PASSWORD = os.getenv("EMAIL_APP_PASSWORD", "").replace(" ", "")
# Gmail (including Gmail read through the Outlook app) -> smtp.gmail.com
# Personal outlook.com/hotmail.com                     -> smtp-mail.outlook.com
# Work/school Microsoft 365                            -> smtp.office365.com
EMAIL_SMTP_HOST = os.getenv("EMAIL_SMTP_HOST", "smtp.gmail.com")
EMAIL_SMTP_PORT = int(os.getenv("EMAIL_SMTP_PORT", "587"))

# Whether Nancy speaks Arabic. "off" (default): she understands Arabic but always answers
# in English, and nothing is sent online. "ar-EG-SalmaNeural": Microsoft's free online
# Egyptian voice (the text she speaks is sent to Microsoft). "offline": the local Piper
# Arabic voice (male, formal accent).
ARABIC_VOICE = os.getenv("ARABIC_VOICE", "off")
