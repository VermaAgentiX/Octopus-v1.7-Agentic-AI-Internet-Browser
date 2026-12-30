
import asyncio
import os
import tempfile
import edge_tts

from PySide6.QtCore import QObject, Signal, Slot, QThread, QUrl
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput


class TTSWorker(QThread):
    ready = Signal(str)
    error = Signal(str)

    def __init__(self, txt, vce, rate):
        super().__init__()
        self.txt = txt
        self.vce = vce
        self.rate = rate

    def run(self):
        try:
            fd, path = tempfile.mkstemp(suffix=".mp3")
            os.close(fd)

            asyncio.run(self.generate(path))
            self.ready.emit(path)

        except Exception as exc:
            self.error.emit(str(exc))

    async def generate(self, path):
        tts = edge_tts.Communicate(
            self.txt,
            self.vce,
            rate=self.rate,
            pitch="-2Hz"
        )
        await tts.save(path)


class VoiceEngine(QObject):
    finished = Signal()
    error = Signal(str)

    def __init__(self):
        super().__init__()

        self.voice = "en-US-GuyNeural"
        self.rate = "-5%"
        self.path = None
        self.worker = None

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)

        self.player.setAudioOutput(self.audio)
        self.player.mediaStatusChanged.connect(self._cleanup)

    def speak(self, txt):
        if not txt.strip():
            return

        if self.worker and self.worker.isRunning():
            self.worker.quit()
            self.worker.wait()

        self.player.stop()

        self.worker = TTSWorker(
            txt,
            self.voice,
            self.rate
        )

        self.worker.ready.connect(self._play)
        self.worker.error.connect(self.error.emit)
        self.worker.start()

    @Slot(str)
    def _play(self, path):
        self.path = path
        self.player.setSource(QUrl.fromLocalFile(path))
        self.player.play()

    def _cleanup(self, status):
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            self.finished.emit()
            if self.path and os.path.exists(self.path):
                os.remove(self.path)
            self.path = None

    def stop(self):
        self.player.stop()

    def set_voice(self, voice):
        self.voice = voice

    def set_rate(self, rate):
        self.rate = rate
