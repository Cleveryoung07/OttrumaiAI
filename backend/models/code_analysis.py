from pydantic import BaseModel, Field, field_validator


class SourceFile(BaseModel):
    path: str = Field(min_length=1, max_length=500)
    content: str = Field(max_length=200000)


class CodeAnalysisRequest(BaseModel):
    source_files: list[SourceFile] = Field(min_length=1, max_length=100)

    @field_validator("source_files")
    @classmethod
    def limit_total_content(cls, files):
        total = sum(len(item.content) for item in files)
        if total > 1000000:
            raise ValueError("Combined source content must not exceed 1,000,000 characters.")
        return files
