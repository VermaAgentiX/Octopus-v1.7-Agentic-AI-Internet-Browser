
import sys

from PySide6.QtWidgets import QApplication
from tts_engine import VoiceEngine

app = QApplication(sys.argv)

tts = VoiceEngine()

tts.error.connect(print)

summary = (
    "Sir, the research is complete. "
    "Five sources have been analyzed. "
    "The results are ready on your display."
)

tts.speak(summary)

sys.exit(app.exec())
