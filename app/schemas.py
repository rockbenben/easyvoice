from typing import Literal
from pydantic import BaseModel, Field

Model = Literal["0.6b", "1.7b"]


class Settings(BaseModel):
    lang: str = "auto"
    voice_id: str = ""
    speed: float = Field(1, ge=.5, le=2)
    temperature: float = Field(.9, ge=.1, le=1.5)
    top_p: float = Field(.9, ge=.1, le=1)


class Speech(Settings):
    text: str
    model: Model = "0.6b"
    locale: str = "zh-Hans"
    top_k: int = Field(50, ge=1, le=100)
    repetition_penalty: float = Field(1, ge=1, le=2)
    max_new_tokens: int = Field(2048, ge=1, le=65536)
    seed: int = Field(0, ge=0, le=2**53-1)


class Preset(Settings):
    name: str


class Edit(BaseModel):
    idx: int = Field(ge=0)
    speaker: str
    text: str
    reroll: bool = False
    model: Model = "0.6b"
