from pydantic import BaseModel, ConfigDict, Field, FiniteFloat


class Option(BaseModel):
    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    path_glob: str | None = None


class Bet(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    probs: dict[str, FiniteFloat]
    stake_fraction: FiniteFloat
    falsifiable_claim: str = Field(min_length=1)


class Bettor(BaseModel):
    id: str
    name: str
    model: str
    lenses: list[str]
    system_prompt: str
    temperature: float = 0.2
    api_base: str | None = None
    fallback_model: str | None = None

