from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class EvaluationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fixture_id: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9-]{0,99}$")
    project_dataset_version_id: str | None = None
    classification_method: Literal["lexical", "semantic", "hybrid", "all"] = "hybrid"
    retrieval_only: bool = False
    completion_model: str | None = None
    prompt_version: Literal["analysis-v1"] = "analysis-v1"
    candidate_limit: int = Field(default=40, ge=1, le=40)
    rrf_k: int = Field(default=60, ge=1, le=100)
    confirm_synthetic_provider_send: Literal[True] | None = None

    @model_validator(mode="after")
    def selected_dataset_and_consent(self) -> "EvaluationCreate":
        if bool(self.fixture_id) == bool(self.project_dataset_version_id):
            raise ValueError("Select exactly one synthetic fixture or project dataset version")
        if self.fixture_id and self.confirm_synthetic_provider_send is not True:
            raise ValueError("Explicit synthetic provider-send confirmation is required")
        return self


class EvaluationDataset(BaseModel):
    id: str
    sha256: str
    review_status: str
    split: str
    cases: int
    family_id: str = ""
    held_out_of: list[str] = Field(default_factory=list)
    kind: str = "synthetic"
    project_dataset_version_id: str | None = None


class EvaluationCatalog(BaseModel):
    datasets: list[EvaluationDataset]
    provider: str
    completion_models: list[str]
    embedding_model: str
    prompt_versions: list[str]
    candidate_limit: int
    top_k: int
    rrf_k: int
