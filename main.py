import os
import sys
from fastapi import FastAPI, HTTPException, Body
from pydantic import BaseModel
from typing import Optional, Dict, Any
from pathlib import Path
from .engine import get_engine

app = FastAPI(title="ComfyUI Manager Service")

class GenerationRequest(BaseModel):
    prompt: str
    character: str
    workflow: Optional[str] = "Donut_Standard.json"
    width: Optional[int] = 1024
    height: Optional[int] = 1024
    seed: Optional[int] = None
    negative_prompt: Optional[str] = None

@app.get("/health")
def health():
    return {"status": "ok", "connected": get_engine().test_connection()}

@app.get("/workflows")
def list_workflows():
    return {"workflows": get_engine().list_workflows()}

@app.post("/generate")
async def generate_image(request: GenerationRequest):
    engine = get_engine()
    
    options = {
        "workflow": request.workflow,
        "width": request.width,
        "height": request.height,
        "seed": request.seed,
        "negative_prompt": request.negative_prompt
    }
    
    try:
        image_data = engine.generate_image(request.prompt, options)
        
        # Save to character directory
        from ..am_character_api.engine import manager as char_manager
        char_path = char_manager.get_character_path(request.character)
        images_dir = char_path / "images"
        images_dir.mkdir(exist_ok=True)
        
        import time
        filename = f"gen_{int(time.time())}.png"
        file_path = images_dir / filename
        
        with open(file_path, "wb") as f:
            f.write(image_data)
            
        return {
            "status": "success",
            "filename": filename,
            "url": f"/character-images/{request.character}/images/{filename}"
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8003)
