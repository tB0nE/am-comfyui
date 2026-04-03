import pytest
import os
import sys
from pathlib import Path

# Add root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../")))

from am_comfyui.engine import get_engine

def test_comfy_connection():
    engine = get_engine()
    assert engine.test_connection() is True

def test_list_workflows():
    engine = get_engine()
    workflows = engine.list_workflows()
    assert len(workflows) > 0
    # Check if Donut_Standard.json is in there
    filenames = [w['filename'] for w in workflows]
    assert "Donut_Standard.json" in filenames

def test_real_generation():
    engine = get_engine()
    prompt = "A cute anime girl with pink hair, high quality"
    options = {"workflow": "Donut_Standard.json"}
    
    print("\n[TEST] Requesting real image generation...")
    image_data = engine.generate_image(prompt, options)
    assert len(image_data) > 1000 # Should be a decent size
    assert image_data[:4] == b'\x89PNG' # PNG header
