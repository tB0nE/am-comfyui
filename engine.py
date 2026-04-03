import json
import os
import time
import requests
import uuid
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

class ComfyEngine:
    def __init__(self, base_url=None, workflows_dir=None):
        self.base_url = base_url or os.getenv("COMFYUI_URL", "http://localhost:8188")
        if workflows_dir:
            self.workflows_dir = Path(workflows_dir)
        else:
            self.workflows_dir = Path(__file__).parent / "workflows"
            
        self.image_generation_dir = self.workflows_dir / "image_generation"
        self.image_caption_dir = self.workflows_dir / "image_caption"
        
        self.workflows_dir.mkdir(exist_ok=True)
        self.image_generation_dir.mkdir(exist_ok=True)
        self.image_caption_dir.mkdir(exist_ok=True)

    def _resolve_workflow_path(self, workflow_name: str) -> Path:
        if not workflow_name:
            workflow_name = "Donut_Standard.json"
            
        # Ensure it has .json extension
        if not workflow_name.endswith(".json"):
            workflow_name += ".json"

        raw_path = Path(workflow_name)
        
        # 1. Check direct path
        if raw_path.exists(): return raw_path
        
        # 2. Check in root workflows dir
        p = self.workflows_dir / workflow_name
        if p.exists(): return p
        
        # 3. Check in subdirs
        p = self.image_generation_dir / workflow_name
        if p.exists(): return p
        
        p = self.image_caption_dir / workflow_name
        if p.exists(): return p

        # Fallback
        return self.image_generation_dir / "Donut_Standard.json"

    def get_workflow_template(self, workflow_name=None):
        if workflow_name is None:
            workflow_name = "Donut_Standard.json"

        try:
            workflow_path = self._resolve_workflow_path(str(workflow_name))
            if not workflow_path.exists():
                raise FileNotFoundError(f"Workflow file not found: {workflow_path}")

            with open(workflow_path, 'r') as f:
                workflow_data = json.load(f)

            if "workflow" in workflow_data:
                return workflow_data["workflow"]
            else:
                return workflow_data
        except Exception as e:
            print(f"Error loading workflow template: {e}")
            raise
    
    def test_connection(self):
        try:
            response = requests.get(f"{self.base_url}/queue", timeout=5)
            return response.status_code == 200
        except Exception:
            return False

    def free_vram(self):
        try:
            print(f"🧹 Freeing ComfyUI VRAM...")
            response = requests.post(f"{self.base_url}/free", json={"unload_models": True}, timeout=10)
            return response.status_code == 200
        except Exception as e:
            print(f"Error freeing VRAM: {e}")
            return False
    
    def get_workflow_config(self, workflow_name):
        name = Path(workflow_name).name if workflow_name else "Donut_Standard.json"
        # Standard configs from KatrinBot
        configs = {
            "Donut_Standard.json": {
                "type": "donut",
                "prompt_node": "319",
                "negative_prompt_node": "473",
                "seed_node": "294",
                "dimensions_node": "465"
            },
            "Donut_NSFW.json": {
                "type": "donut", 
                "prompt_node": "319",
                "negative_prompt_node": "473", 
                "seed_node": "294",
                "dimensions_node": "465"
            },
            "jibMixQwen.json": {
                "type": "qwen",
                "prompt_node": "6",
                "negative_prompt_node": "7",
                "seed_node": "3",
                "dimensions_node": "72"
            },
            "ZImage_Base.json": {
                "type": "donut",
                "prompt_node": "319",
                "negative_prompt_node": "473",
                "seed_node": "294",
                "dimensions_node": "465"
            }
        }
        return configs.get(name, configs["Donut_Standard.json"])

    def generate_image(self, prompt, options=None, keep_model_loaded=False):
        if options is None: options = {}
            
        try:
            if not self.test_connection():
                raise Exception(f"Cannot connect to ComfyUI at {self.base_url}")
            
            workflow_key = options.get('workflow', 'Donut_Standard.json')
            workflow = json.loads(json.dumps(self.get_workflow_template(workflow_key)))
            config = self.get_workflow_config(workflow_key)
            
            # Set prompts
            if config["prompt_node"] in workflow:
                workflow[config["prompt_node"]]["inputs"]["text"] = prompt
            
            if config["negative_prompt_node"] in workflow:
                neg = options.get('negative_prompt', 'blurry, low quality, distorted')
                if config["type"] == "donut":
                    workflow[config["negative_prompt_node"]]["inputs"]["92"]["inputs"]["text"] = neg
                else:
                    workflow[config["negative_prompt_node"]]["inputs"]["text"] = neg
            
            # Dimensions
            if config["dimensions_node"] in workflow:
                workflow[config["dimensions_node"]]["inputs"]["width"] = options.get('width', 1024)
                workflow[config["dimensions_node"]]["inputs"]["height"] = options.get('height', 1024)
            
            # Seed
            if config["seed_node"] in workflow:
                workflow[config["seed_node"]]["inputs"]["seed"] = options.get('seed', int(time.time()) % 1000000000)
            
            client_id = str(uuid.uuid4())
            response = requests.post(f"{self.base_url}/prompt", json={"prompt": workflow, "client_id": client_id}, timeout=30)
            
            if response.status_code != 200:
                raise Exception(f"ComfyUI Error: {response.text}")
            
            prompt_id = response.json().get("prompt_id")
            image_data = self.wait_for_completion(prompt_id, max_wait_time=options.get('timeout', 120))

            if not keep_model_loaded:
                self.free_vram()

            return image_data
            
        except Exception as e:
            print(f"Generation error: {e}")
            raise

    def wait_for_completion(self, prompt_id, max_wait_time=120):
        start_time = time.time()
        while time.time() - start_time < max_wait_time:
            try:
                history_res = requests.get(f"{self.base_url}/history/{prompt_id}", timeout=10)
                if history_res.status_code == 200:
                    history_data = history_res.json()
                    if prompt_id in history_data:
                        outputs = history_data[prompt_id].get("outputs", {})
                        for node_id, node_output in outputs.items():
                            if "images" in node_output:
                                images = node_output["images"]
                                if images:
                                    img = images[0]
                                    return self.get_image(img["filename"], img.get("subfolder", ""))
                time.sleep(2)
            except Exception:
                time.sleep(2)
        raise Exception("Timeout waiting for image")

    def get_image(self, filename, subfolder=""):
        params = {"filename": filename, "subfolder": subfolder}
        res = requests.get(f"{self.base_url}/view", params=params, timeout=30)
        if res.status_code == 200:
            return res.content
        raise Exception(f"Failed to download image: {res.status_code}")

    def list_workflows(self):
        workflow_list = []
        for file_path in sorted(self.image_generation_dir.glob("*.json")):
            workflow_list.append({
                "filename": file_path.name,
                "name": file_path.stem.replace("_", " ").title()
            })
        return workflow_list

# Singleton
_engine = None
def get_engine():
    global _engine
    if _engine is None:
        _engine = ComfyEngine()
    return _engine
