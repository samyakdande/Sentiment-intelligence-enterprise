from elevenlabs.client import ElevenLabs
from elevenlabs import save
import os
from dotenv import load_dotenv
import os

load_dotenv()

from elevenlabs.client import ElevenLabs

client = ElevenLabs(
    api_key=os.getenv("ELEVENLABS_API_KEY")
)

audio = client.text_to_speech.convert(
    voice_id="21m00Tcm4TlvDq8ikWAM",  # Example voice (Rachel)
    model_id="eleven_multilingual_v2",
    text="मी प्रशांत डांडे आहे आणि मी एक प्राध्यापक आहे",
)

save(audio, "output.mp3")