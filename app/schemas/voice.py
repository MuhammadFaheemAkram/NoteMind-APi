from pydantic import BaseModel, Field

# Under the 1 MB that nginx lets through (deploy/ec2/nginx-apis.conf). Three minutes of AAC with
# 32 kbit/s are about 0.8 MB.
MAX_RECORDING_BYTES = 1_000_000
# What phones call the formats, and what Google calls them.
RECORDING_TYPES = {
    "audio/m4a": "audio/m4a",
    "audio/x-m4a": "audio/m4a",
    "audio/mp4": "audio/m4a",
    "audio/aac": "audio/aac",
    "audio/mpeg": "audio/mp3",
    "audio/mp3": "audio/mp3",
    "audio/ogg": "audio/ogg",
    "audio/wav": "audio/wav",
}


class VoiceNote(BaseModel):
    """With the names of a note, so the app can save it with `PUT /notes/{local_id}`."""

    title: str
    content: str = Field(description="The tidy note, in Latin letters.")
    transcript: str = Field(description="What was said, word for word, in any letters.")
