import re
from pathlib import Path

_ROOT = Path(__file__).parents[2]


def test_homepage_offers_local_and_ci_setup_before_the_first_review_example() -> None:
    homepage = (_ROOT / "docs/index.md").read_text(encoding="utf-8")
    intro = homepage.split("```mermaid", 1)[0]
    assert "(tutorial/getting-started.md)" in intro
    assert "(how-to/use-as-github-action.md)" in intro
    for host in ("gitlab", "gitea", "forgejo", "azure-devops"):
        assert f"(how-to/review-on-{host}.md)" in intro


def test_homepage_shows_change_diagram_example() -> None:
    homepage = (_ROOT / "docs/index.md").read_text(encoding="utf-8")

    assert "```mermaid\nflowchart LR" in homepage
    assert "(changed)" in homepage
    assert "(new)" in homepage
    assert 'queue["Order events' in homepage
    assert 'worker["Notification worker' in homepage
    assert 'email["Email provider' in homepage
    assert "how-to/generate-a-change-diagram.md" in homepage


def test_homepage_overview_is_concise_without_hiding_features() -> None:
    homepage = (_ROOT / "docs/index.md").read_text(encoding="utf-8")
    overview = homepage.split("## Start here", 1)[0].casefold()

    assert len(re.findall(r"\b[\w'-]+\b", overview)) <= 400
    for feature in (
        "correctness",
        "security",
        "performance",
        "complexity",
        "tests",
        "documentation",
        "deprecations",
        "intent",
        "ponytail",
        "architecture",
    ):
        assert feature in overview


def test_model_selection_guide_is_linked_from_readme_and_docs_nav() -> None:
    guide = "how-to/choose-a-review-model.md"
    guide_text = (_ROOT / "docs" / guide).read_text(encoding="utf-8")
    readme = (_ROOT / "README.md").read_text(encoding="utf-8")
    mkdocs = (_ROOT / "mkdocs.yml").read_text(encoding="utf-8")

    assert "## Cloud Models" in guide_text
    assert "## Local Models" in guide_text
    assert f"docs/{guide}" in readme
    assert f"Choose a review model: {guide}" in mkdocs


def test_docs_footer_links_the_feature_complete_sister_project() -> None:
    mkdocs = (_ROOT / "mkdocs.yml").read_text(encoding="utf-8")
    social = mkdocs.split("\nextra:\n", 1)[1].split("\n\n", 1)[0]

    assert "  social:\n" in social
    assert "link: https://feature-complete.coles.codes/" in social
    assert "link: https://github.com/MattJColes/lgtmaybe" in social
