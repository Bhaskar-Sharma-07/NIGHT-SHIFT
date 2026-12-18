"""Unit tests for orchestrator functionalities and lifecycle transitions."""

import json
from unittest.mock import patch, mock_open
import pytest
from orchestrator.state_store import load_state, save_state
from orchestrator.runner import run_cycle


@patch("orchestrator.state_store.os.path.exists", return_value=True)
@patch("builtins.open", new_callable=mock_open, read_data="{}")
def test_load_empty_state(mock_file, mock_exists):
    """Test loading state when no file exists or state is empty."""
    result = load_state("dummy_path.json")
    assert result == {"processed_ids": [], "job_states": {}}


@patch("orchestrator.state_store.os.replace")
@patch("builtins.open", new_callable=mock_open)
def test_save_state_atomic(mock_file, mock_replace):
    """Test atomic state saving ensures no corruption."""
    state = {"processed_ids": ["id1", "id2"], "job_states": {}}
    save_state("dummy_path.json", state)
    written = "".join(c.args[0] for c in mock_file().write.call_args_list)
    assert written == json.dumps(state, indent=2, ensure_ascii=False)
    mock_replace.assert_called_once()


@pytest.mark.parametrize("dry_run", [True, False])
@patch("orchestrator.runner.load_state", return_value={"processed_ids": [], "job_states": {}})
@patch("orchestrator.runner.save_state")
@patch("orchestrator.runner.run_scout", return_value=[])
@patch("orchestrator.runner.run_worker")
@patch("orchestrator.runner.run_reviewer")
def test_full_cycle(mock_reviewer, mock_worker, mock_scout, mock_save, mock_load, dry_run):
    
    """Test a complete orchestration cycle."""
    mock_load.return_value = {
        "processed_ids": [],
        "job_states": {
            "job_discovered": {"status": "discovered", "job_id": "job_discovered"},
        },
    }

    mock_worker.return_value = {
        "status": "worked",
        "job_id": "job_discovered",
    }
    expected = "dry_run_complete" if dry_run else "completed"
    mock_reviewer.return_value = {
        "status": expected,
        "job_id": "job_discovered",
    }

    config = {"max_jobs_per_cycle": 5}
    completed_jobs = run_cycle(config, "state.json", dry_run=dry_run)

    assert len(completed_jobs) == 1
    assert completed_jobs[0]["status"] == expected
    mock_worker.assert_called_once()
    mock_reviewer.assert_called_once()
    mock_save.assert_called()