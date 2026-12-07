from pydantic import BaseModel
from typing import Literal, Optional

ChunkStrategy = Literal["recursive", "legal_article"]

class ProcessRequest(BaseModel): # new schema for process endpoint request body using Pydantic validation
    file_id: str = None # make it optionally default is none
    chunk_size: Optional[int] = 100
    overlap_size: Optional[int] = 20
    chunk_strategy: ChunkStrategy = "recursive"
    do_reset: Optional[int] = 0


class DatasetImportRequest(BaseModel):
    chunk_strategy: ChunkStrategy = "recursive"
    dataset_path: str
    chunk_size: Optional[int] = 100
    overlap_size: Optional[int] = 20
    do_reset: Optional[int] = 0