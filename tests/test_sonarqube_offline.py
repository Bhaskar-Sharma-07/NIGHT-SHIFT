import os
import unittest
from unittest.mock import patch, MagicMock
from agents.tools.sonarqube_client import SonarQubeClient

class TestSonarQubeClientOffline(unittest.TestCase):
    @patch.dict(os.environ, {"SONARQUBE_TOKEN": "test-token", "SONARQUBE_PROJECT_KEY": "test-project"})
    @patch("requests.get")
    def test_quality_gate_nested_ok_zero_issues(self, mock_get):
        mock_resp_qg = MagicMock()
        mock_resp_qg.status_code = 200
        mock_resp_qg.json.return_value = {"projectStatus": {"status": "OK"}}

        mock_resp_issues = MagicMock()
        mock_resp_issues.status_code = 200
        mock_resp_issues.json.return_value = {"total": 0, "issues": []}

        mock_get.side_effect = [mock_resp_qg, mock_resp_issues]

        client = SonarQubeClient()
        res = client.check_new_security_issues()
        self.assertEqual(res.get("total"), 0)

    @patch.dict(os.environ, {"SONARQUBE_TOKEN": "test-token", "SONARQUBE_PROJECT_KEY": "test-project"})
    @patch("requests.get")
    def test_quality_gate_error_fail_closed(self, mock_get):
        mock_resp_qg = MagicMock()
        mock_resp_qg.status_code = 200
        mock_resp_qg.json.return_value = {"projectStatus": {"status": "ERROR"}}

        mock_get.return_value = mock_resp_qg

        client = SonarQubeClient()
        res = client.check_new_security_issues()
        self.assertEqual(res.get("status"), "ERROR")
        self.assertFalse(res.get("checked"))

    @patch.dict(os.environ, {"SONARQUBE_TOKEN": "test-token", "SONARQUBE_PROJECT_KEY": "test-project", "SONARQUBE_ORGANIZATION": "my-org"})
    @patch("requests.get")
    def test_organization_inclusion(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"projectStatus": {"status": "OK"}}
        mock_resp_issues = MagicMock()
        mock_resp_issues.status_code = 200
        mock_resp_issues.json.return_value = {"total": 0}
        mock_get.side_effect = [mock_resp, mock_resp_issues]

        client = SonarQubeClient()
        client.check_new_security_issues()
        _, kwargs = mock_get.call_args_list[0]
        self.assertEqual(kwargs["params"]["organization"], "my-org")

    @patch.dict(os.environ, {"SONARQUBE_TOKEN": "test-token", "SONARQUBE_PROJECT_KEY": "test-project"})
    @patch("requests.get")
    def test_pull_request_branch_forwarding(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"projectStatus": {"status": "OK"}}
        mock_resp_issues = MagicMock()
        mock_resp_issues.status_code = 200
        mock_resp_issues.json.return_value = {"total": 0}
        mock_get.side_effect = [mock_resp, mock_resp_issues]

        client = SonarQubeClient()
        client.check_new_security_issues(pull_request=123)
        _, kwargs = mock_get.call_args_list[0]
        self.assertEqual(kwargs["params"]["pullRequest"], 123)
