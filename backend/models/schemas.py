from pydantic import BaseModel
from typing import Optional, Dict, Any, List
from enum import Enum

class DiagramFormat(str, Enum):
    SVG = "svg"
    PNG = "png"
    HTML = "html"

class HistoryMessage(BaseModel):
    role: str  # "user" or "assistant"
    content: str

class ChatMessage(BaseModel):
    content: str
    current_yaml: Optional[str] = None
    timestamp: Optional[str] = None
    provider: Optional[str] = None
    model: Optional[str] = None
    history: Optional[List[HistoryMessage]] = None  # Conversation history

class CircuitRequest(BaseModel):
    yaml_content: str
    format: DiagramFormat = DiagramFormat.SVG

class CircuitResponse(BaseModel):
    success: bool
    diagram_data: Optional[str] = None
    bom_data: Optional[str] = None
    error: Optional[str] = None
    format: DiagramFormat

class LLMResponse(BaseModel):
    content: str
    yaml_generated: Optional[str] = None
    suggestions: Optional[list] = None