from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
import json
import asyncio
from typing import Dict, List
import os
from dotenv import load_dotenv

from services.schemdraw_service import SchemdrawService
from services.llm_service import LLMService
from models.schemas import ChatMessage, CircuitRequest, CircuitResponse

# Try to import the new WireViz Schematic service
try:
    from services.wireviz_schematic_service import WireVizSchematicService
    WIREVIZ_SCHEMATIC_AVAILABLE = True
except ImportError as e:
    WIREVIZ_SCHEMATIC_AVAILABLE = False
    print(f"WireViz Schematic service not available: {e}")

load_dotenv()

# Rate limiting
limiter = Limiter(key_func=get_remote_address)
app = FastAPI(title="PCB Schematic Chat App", version="1.0.0")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Services - use WireViz Schematic if available, fallback to Schemdraw
if WIREVIZ_SCHEMATIC_AVAILABLE:
    diagram_service = WireVizSchematicService()
    print("Using WireViz Schematic service for diagram generation")
else:
    diagram_service = SchemdrawService()
    print("Using Schemdraw service for diagram generation (fallback)")

llm_service = LLMService()

# WebSocket connections
active_connections: List[WebSocket] = []

class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def send_personal_message(self, message: str, websocket: WebSocket):
        await websocket.send_text(message)

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            await connection.send_text(message)

manager = ConnectionManager()

@app.get("/")
async def root():
    return {"message": "PCB Schematic Chat App API"}

@app.post("/api/chat")
@limiter.limit("60/minute")
async def chat_endpoint(request: Request, message: ChatMessage):
    """Process chat message and return LLM response with Circuit YAML"""
    try:
        print(f"Chat request - content: {message.content[:50]}..., history_len: {len(message.history) if message.history else 0}")
        response = await llm_service.process_message(
            message.content,
            message.current_yaml,
            getattr(message, 'provider', None),
            getattr(message, 'model', None),
            message.history  # Pass conversation history
        )
        print(f"Chat response - content_len: {len(response.content)}, has_yaml: {response.yaml_generated is not None}")
        return {"response": response}
    except Exception as e:
        import traceback
        print(f"Chat endpoint error: {str(e)}")
        print(traceback.format_exc())
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/models")
async def get_available_models():
    """Get available AI models for each provider"""
    try:
        models = llm_service.get_available_models()
        return {
            "models": models,
            "current_provider": llm_service.current_provider,
            "current_model": llm_service.current_model
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/set-model")
async def set_model(model_config: dict):
    """Set the current AI provider and model"""
    try:
        provider = model_config.get("provider")
        model = model_config.get("model")
        
        if not provider or not model:
            raise HTTPException(status_code=400, detail="Provider and model are required")
            
        success = llm_service.set_model(provider, model)
        if not success:
            raise HTTPException(status_code=400, detail="Invalid provider or model")
            
        return {
            "success": True,
            "current_provider": llm_service.current_provider,
            "current_model": llm_service.current_model
        }
    except Exception as e:
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/generate-diagram", response_model=CircuitResponse)
@limiter.limit("30/minute")
async def generate_diagram(request: Request, circuit_request: CircuitRequest):
    """Generate circuit diagram from YAML"""
    try:
        result = await diagram_service.generate_diagram(circuit_request.yaml_content, circuit_request.format)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            message_data = json.loads(data)
            
            if message_data["type"] == "yaml_update":
                # Process YAML and generate diagram
                yaml_content = message_data["content"]
                try:
                    result = await diagram_service.generate_diagram(yaml_content)
                    await manager.send_personal_message(
                        json.dumps({
                            "type": "diagram_update",
                            "success": True,
                            "data": result.dict()
                        }),
                        websocket
                    )
                except Exception as e:
                    await manager.send_personal_message(
                        json.dumps({
                            "type": "diagram_update",
                            "success": False,
                            "error": str(e)
                        }),
                        websocket
                    )
            
    except WebSocketDisconnect:
        manager.disconnect(websocket)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)