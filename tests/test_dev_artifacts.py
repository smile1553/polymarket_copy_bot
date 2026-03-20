from pathlib import Path


def test_makefile_contains_demo_target():
    makefile = Path("Makefile").read_text()

    assert "demo:" in makefile
    assert "test:" in makefile
    assert "migrate:" in makefile


def test_docs_and_env_artifacts_exist():
    assert Path(".env.example").exists()
    assert Path("docs/architecture.md").exists()
    assert Path("docs/demo_walkthrough.md").exists()
    assert Path("docs/api_overview.md").exists()
    assert Path("docs/security_posture.md").exists()
