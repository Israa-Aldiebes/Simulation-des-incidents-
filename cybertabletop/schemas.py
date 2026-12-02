from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Incident = Literal["Ransomware", "Phishing", "Fuite de données",
                   "Compromission de compte administrateur", "DDoS", "Indisponibilité de système"]
Criterion = Literal["qualification", "confinement", "coordination", "preuves", "reprise"]


class Exercise(BaseModel):
    incident: Incident
    sector: str = Field(min_length=2, max_length=80)
    difficulty: Literal["Débutant", "Intermédiaire", "Avancé"]
    count: int = Field(ge=2, le=8)


class Scene(BaseModel):
    title: str = Field(min_length=4, max_length=160)
    brief: str = Field(min_length=20, max_length=1200)
    minute: int = Field(ge=0, le=10080)
    criteria: list[Criterion] = Field(min_length=1, max_length=5)

    @field_validator("criteria")
    @classmethod
    def unique_criteria(cls, values):
        if len(set(values)) != len(values):
            raise ValueError("Critères dupliqués")
        return values


class Plan(BaseModel):
    title: str = Field(min_length=4, max_length=160)
    organization: str = Field(min_length=2, max_length=120)
    context: str = Field(min_length=12, max_length=1500)
    description: str = Field(min_length=12, max_length=1500)
    events: list[Scene] = Field(min_length=2, max_length=8)
    objectives: list[str] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def chronological(self):
        minutes = [e.minute for e in self.events]
        if minutes != sorted(set(minutes)):
            raise ValueError("Les minutes doivent être strictement croissantes")
        return self


class DecisionInput(BaseModel):
    event: int = Field(ge=0, le=7)
    text: str = Field(min_length=5, max_length=2500)

    @field_validator("text", mode="before")
    @classmethod
    def strip_text(cls, value):
        return value.strip() if isinstance(value, str) else value


class Consequence(BaseModel):
    observation: str = Field(min_length=12, max_length=700)
    focus: Literal["coordination", "continuité", "incertitude", "preuves", "qualification", "reprise"] = "incertitude"
    follow_up: str | None = Field(default=None, max_length=300)
    next_development: str | None = Field(default=None, max_length=450)


class FinalConsequence(BaseModel):
    observation: str = Field(min_length=12, max_length=700)


class ContinuingConsequence(Consequence):
    follow_up: str = Field(min_length=12, max_length=300)
    next_development: str = Field(min_length=12, max_length=450)


class Review(BaseModel):
    covered: list[Criterion] = Field(max_length=5)
    feedback: str = Field(min_length=8, max_length=900)
    source_ids: list[int] = Field(default_factory=list, max_length=4)


class Narrative(BaseModel):
    summary: str = Field(min_length=12, max_length=1000)
    strengths: list[str] = Field(max_length=6)
    gaps: list[str] = Field(max_length=6)
    recommendations: list[str] = Field(min_length=1, max_length=6)


class Credentials(BaseModel):
    username: str = Field(pattern=r"^[a-z][a-z0-9_.-]{2,31}$")
    password: str = Field(min_length=12, max_length=128)


class Registration(Credentials):
    model_config = ConfigDict(extra="forbid")


class Account(Credentials):
    role: Literal["admin", "participant", "encadrant"] = "participant"
