"""Stage 1 stub speech adapter (PLAN.md section 5b).

SIMULATION ONLY. It does not capture, recognise or produce real speech.
Transcription returns the fixed text of a preset phrase; synthesis returns no
audio. It makes no network calls and keeps nothing. Stage 2 replaces it with a
client for the local `speech` service, after separate approval.
"""

from __future__ import annotations

# Preset phrases for the simulated microphone. The web app shows the same IDs.
SIMULATED_PHRASES = {
    "hi_crop": "मेरी फसल कैसी बढ़ रही है?",
    "hinglish_crop": "Meri fasal kaisi badh rahi hai?",
    "en_crop": "How is my crop growing?",
    "hi_crop_village": "नमूना गाँव में फसल कैसी बढ़ रही है?",
    "en_crop_village": "How are the crops growing in Sample village?",
    "hi_village": "नमूना गाँव",
    "en_village": "Sample village",
    "hi_unsupported": "आज मंडी में गेहूँ का भाव क्या है?",
    "en_unsupported": "Is there standing water in my field?",
    "hinglish_switch_en": "English mein batao",
    "en_switch_hi": "Reply in Hindi",
}


class TranscriptionError(Exception):
    pass


class StubSpeechAdapter:
    provider_id = "local_stub"
    is_external = False
    supports_audio = False
    supports_synthesis = True

    def transcribe_simulated(self, phrase_id: str) -> str:
        if phrase_id not in SIMULATED_PHRASES:
            raise TranscriptionError("TRANSCRIPTION_FAILED")
        return SIMULATED_PHRASES[phrase_id]

    def transcribe_audio(self, audio: bytes, content_type: str, language: str) -> dict:
        # The stub cannot hear real audio.
        raise TranscriptionError("TRANSCRIPTION_FAILED")

    def synthesize(self, text: str, language: str) -> dict:
        return {"simulated": True, "audio": None, "language": language, "characters": len(text)}
