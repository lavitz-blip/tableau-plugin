"""Names and MCP URL a build variant produces for the Claude platform."""

import json
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "build"))
import build  # noqa: E402

URL = "https://mcp.example.com:3927/tableau-mcp"


@pytest.fixture
def out_root():
    # Short path on purpose: the skills' template file names push a build past
    # Windows' 260-character limit when it sits under pytest's deep tmp_path.
    root = Path(tempfile.mkdtemp(prefix="pb"))
    yield root
    shutil.rmtree(root, ignore_errors=True)


def built(out_root, variant, mcp_url=None):
    dist = build.build_platform("claude", out_root=out_root, variant=variant, mcp_url=mcp_url)
    read = lambda rel: json.loads((dist / rel).read_text(encoding="utf-8"))
    return (
        read(".claude-plugin/marketplace.json"),
        read("plugins/tableau/.claude-plugin/plugin.json"),
        read("plugins/tableau/.mcp.json")["mcpServers"],
    )


def test_self_hosted_variant_names_and_url(out_root):
    marketplace, plugin, servers = built(out_root, "self-hosted", URL)

    assert marketplace["name"] == "tableau-plugin-self-hosted"
    assert [p["name"] for p in marketplace["plugins"]] == ["tableau-plugin-self-hosted"]
    assert plugin["name"] == "tableau-plugin-self-hosted"
    assert list(servers) == ["TableauSelfHosted"]
    assert servers["TableauSelfHosted"]["url"] == URL


def test_self_hosted_requires_mcp_url(out_root):
    with pytest.raises(SystemExit, match="--mcp-url"):
        built(out_root, "self-hosted")


def test_mcp_url_rejected_for_other_variants(out_root):
    with pytest.raises(SystemExit, match="--mcp-url"):
        built(out_root, "test", URL)


def test_mcp_url_must_be_http(out_root):
    with pytest.raises(SystemExit, match="http"):
        built(out_root, "self-hosted", "mcp.example.com")


def test_cli_forwards_mcp_url_to_build_and_check(monkeypatch, tmp_path):
    calls = []

    def fake_build(platform, out_root=None, variant="prod", slim=False, mcp_url=None):
        calls.append((variant, mcp_url))
        dist = tmp_path / f"{platform}-{variant}"
        dist.mkdir(exist_ok=True)
        return dist

    monkeypatch.setattr(build, "build_platform", fake_build)
    monkeypatch.setattr(build, "DIST_DIR", tmp_path)
    monkeypatch.setattr(build, "dirs_equal", lambda a, b: True)
    args = ["build.py", "claude", "--variant", "self-hosted", "--mcp-url", URL]

    monkeypatch.setattr(sys, "argv", args)
    build.main()
    monkeypatch.setattr(sys, "argv", args + ["--check"])
    with pytest.raises(SystemExit) as done:
        build.main()

    assert done.value.code == 0
    assert calls == [("self-hosted", URL), ("self-hosted", URL)]


def test_test_variant_unchanged(out_root):
    marketplace, plugin, servers = built(out_root, "test")

    assert marketplace["name"] == "tableau-plugin-test"
    assert plugin["name"] == "tableau-test"
    assert list(servers) == ["TableauTest"]
    assert servers["TableauTest"]["url"] == "https://test.mcp.tableau.com"


def test_default_build_unchanged(out_root):
    marketplace, plugin, servers = built(out_root, "prod")

    assert marketplace["name"] == "tableau-plugin"
    assert plugin["name"] == "tableau"
    assert servers["Tableau"]["url"] == "https://mcp.tableau.com"
