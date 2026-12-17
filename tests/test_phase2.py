"""Phase 2 tests: Figma 5-screen SVG validity and interactive web UI shell."""

import xml.etree.ElementTree as ET
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_reports_phase_2_completed() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["current_phase"] >= 2
    assert data["phases"][1]["status"] == "completed"


def test_studio_web_shell_and_assets_served() -> None:
    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert "CloudEagle Integration Studio" in root_resp.text
    assert "/figma/cloudeagle_studio_frames.svg" in root_resp.text

    css_resp = client.get("/static/styles.css")
    assert css_resp.status_code == 200

    js_resp = client.get("/static/app.js")
    assert js_resp.status_code == 200


def test_figma_svg_is_valid_xml_with_five_frames() -> None:
    svg_resp = client.get("/figma/cloudeagle_studio_frames.svg")
    assert svg_resp.status_code == 200

    svg_path = Path(__file__).resolve().parent.parent / "figma" / "cloudeagle_studio_frames.svg"
    tree = ET.parse(svg_path)
    root = tree.getroot()
    group_ids = {elem.attrib.get("id") for elem in root.iter() if elem.attrib.get("id")}

    expected_frames = {
        "Frame_1_API_Doc_Intake",
        "Frame_2_Auth_Scopes",
        "Frame_3_Code_Inspector",
        "Frame_4_Safeguards_Sandbox",
        "Frame_5_Prod_Promotion",
    }
    assert expected_frames.issubset(group_ids)
