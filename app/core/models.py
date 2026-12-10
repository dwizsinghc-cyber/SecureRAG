
from dataclasses import dataclass, field
from uuid import uuid4


@dataclass
class Document:
    filename: str
    text: str
    id: str = field(default_factory=lambda: str(uuid4()))


@dataclass
class Chunk:
    document_id: str
    text: str
    chunk_index: int
    id: str = field(default_factory=lambda: str(uuid4()))
