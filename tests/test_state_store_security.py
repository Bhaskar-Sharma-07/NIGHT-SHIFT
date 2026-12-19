import json
import tempfile
from pathlib import Path
import pytest
from orchestrator.state_store import load_state, save_state

def test_load_empty_state_allowed_dir(tmp_path):
    """Test loading state when file does not exist within tmp_path."""
    state_file = tmp_path / "state.json"
    result = load_state(str(state_file), allowed_dir=str(tmp_path))
    assert result == {"processed_ids": [], "job_states": {}}

def test_save_and_load_state_normal(tmp_path):
    """Test normal save and load inside allowed root."""
    state_file = tmp_path / "sub" / "state.json"
    state = {"processed_ids": ["1"], "job_states": {"1": {"status": "completed"}}}
    save_state(str(state_file), state, allowed_dir=str(tmp_path))
    
    loaded = load_state(str(state_file), allowed_dir=str(tmp_path))
    assert loaded == state

def test_reject_path_traversal(tmp_path):
    """Test rejecting ../ traversal outside allowed root."""
    sub_dir = tmp_path / "sub"
    sub_dir.mkdir()
    traversal_path = sub_dir / ".." / "outside.json"
    
    with pytest.raises(ValueError, match="escapes allowed directory"):
        load_state(str(traversal_path), allowed_dir=str(sub_dir))

    with pytest.raises(ValueError, match="escapes allowed directory"):
        save_state(str(traversal_path), {}, allowed_dir=str(sub_dir))

def test_reject_absolute_path_outside(tmp_path):
    """Test rejecting absolute path outside allowed root."""
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    outside_file = outside_dir / "state.json"
    
    allowed_dir = tmp_path / "allowed"
    allowed_dir.mkdir()

    with pytest.raises(ValueError, match="escapes allowed directory"):
        load_state(str(outside_file), allowed_dir=str(allowed_dir))

    with pytest.raises(ValueError, match="escapes allowed directory"):
        save_state(str(outside_file), {}, allowed_dir=str(allowed_dir))
