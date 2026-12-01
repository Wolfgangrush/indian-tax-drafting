"""Cross-file consistency, packaging, TOML/YAML, and legal-accuracy checks."""

import json
import re
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
AGENTS_DIR = REPO_ROOT / "agents"
SKILLS_DIR = REPO_ROOT / "skills"
GEMINI_CMD_DIR = (
    REPO_ROOT / ".gemini" / "commands"
    if (REPO_ROOT / ".gemini" / "commands").exists()
    else REPO_ROOT / "dot-gemini" / "commands"
)

EXPECTED_CASE_SKILLS = [
    "cit-appeals-form-35-draft",
    "itat-appeal-form-36-draft",
    "high-court-appeal-section-260a-draft",
    "section-12a-registration-form-10a-draft",
    "section-148a-reopening-objection-draft",
    "section-271-270a-penalty-reply-draft",
    "section-263-revision-objection-draft",
    "section-264-revision-application-draft",
    "section-201-tds-default-reply-draft",
    "section-144c-drp-objection-draft",
]


def _parse_frontmatter(md_path: Path) -> dict[str, str]:
    text = md_path.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---\n", text, flags=re.DOTALL)
    assert match is not None, f"Missing YAML frontmatter in {md_path}"
    data: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        assert ":" in line, f"Malformed frontmatter line in {md_path}: {line!r}"
        key, val = line.split(":", 1)
        data[key.strip()] = val.strip()
    return data


def test_packaging_and_version_consistency() -> None:
    """plugin.json, requirements.txt, pyproject.toml, and CHANGELOG.md are aligned."""
    plugin_data = json.loads(
        (REPO_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
    )
    for key in ("name", "version", "description"):
        assert key in plugin_data and plugin_data[key]
    assert isinstance(plugin_data["repository"], str)

    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"[{plugin_data['version']}]" in changelog

    req_text = (REPO_ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "python-docx" in req_text

    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    deps = pyproject["project"]["dependencies"]
    assert any(dep.startswith("python-docx") for dep in deps)


def test_gemini_commands_toml_valid_and_consistent() -> None:
    """All Gemini CLI .toml commands parse cleanly and match canonical pipeline contracts."""
    toml_files = sorted(GEMINI_CMD_DIR.glob("*.toml"))
    assert len(toml_files) == 7

    for path in toml_files:
        parsed = tomllib.loads(path.read_text(encoding="utf-8"))
        assert "description" in parsed and "prompt" in parsed
        prompt = parsed["prompt"]
        assert "$(pwd)" in prompt
        assert "Rule 44CA" not in prompt
        assert "44CA" not in prompt
        assert "bench-config" not in prompt
        assert "{{bench_config." not in prompt
        assert "{{case_config." not in prompt
        assert "pre/post-2023" not in prompt
        assert "parent `ailawfirm-india` CLI" not in prompt
        assert "10 standalone skills" in prompt

    pipeline_prompt = tomllib.loads(
        (GEMINI_CMD_DIR / "pipeline.toml").read_text(encoding="utf-8")
    )["prompt"]
    assert "Verifier | draft-v1.md" in pipeline_prompt
    assert "Refiner | draft-v1.md" in pipeline_prompt
    assert "final-draft.md + final-draft.docx" in pipeline_prompt
    assert "no Ollama runner or `ailawfirm-india` CLI is bundled" in pipeline_prompt

    overseer_desc = tomllib.loads(
        (GEMINI_CMD_DIR / "overseer.toml").read_text(encoding="utf-8")
    )["description"]
    assert "final-draft.md" in overseer_desc


def test_agents_frontmatter_tools_security_and_contracts() -> None:
    """All 6 agents have valid frontmatter, security boundaries, quoted paths, and accurate privacy text."""
    for agent_name in ("reader", "format", "drafter", "verifier", "refiner", "overseer"):
        md_path = AGENTS_DIR / agent_name / f"{agent_name}.md"
        fm = _parse_frontmatter(md_path)
        assert fm["name"] == agent_name
        assert "Write" in fm["allowed-tools"]

        text = md_path.read_text(encoding="utf-8")
        assert "## Untrusted-document security boundary" in text
        for line in text.splitlines():
            if "pair_md_to_docx.sh" in line and "<case-folder>/" in line:
                assert '"<case-folder>/' in line, f"Unquoted <case-folder> path in {md_path}: {line}"

    overseer_text = (AGENTS_DIR / "overseer" / "overseer.md").read_text(encoding="utf-8")
    assert "`<case-folder>/final-draft.md`" in overseer_text

    refiner_text = (AGENTS_DIR / "refiner" / "refiner.md").read_text(encoding="utf-8")
    assert "Times New Roman 14 pt" in refiner_text
    assert "no footer" in refiner_text
    assert "strictly on the user's local machine" not in refiner_text
    assert "underlying AI never holds real values" not in refiner_text
    assert "local text-replace pass, not a model call" not in refiner_text

    verifier_text = (AGENTS_DIR / "verifier" / "verifier.md").read_text(encoding="utf-8")
    assert "before the draft leaves the user's machine" not in verifier_text
    assert "Rule 44CA" not in verifier_text

    drafter_text = (AGENTS_DIR / "drafter" / "drafter.md").read_text(encoding="utf-8")
    assert "Rule 44CA" not in drafter_text
    assert "rule 44CA" not in drafter_text
    assert "Stage 5 (Refiner)" in drafter_text


def test_case_skills_orchestration_placeholders_and_legal_accuracy() -> None:
    """All 10 case-type skills declare Agent orchestration, clean placeholders, and verified statutes."""
    for skill_name in EXPECTED_CASE_SKILLS:
        skill_path = SKILLS_DIR / skill_name / "SKILL.md"
        fm = _parse_frontmatter(skill_path)
        assert fm["name"] == skill_name
        assert "Agent" in fm["allowed-tools"]
        text = skill_path.read_text(encoding="utf-8")
        assert "## Pipeline orchestration" in text
        assert "[bench city]" not in text
        assert "[Your Bench]" not in text
        for required_key in ("case_type_line:", "form_number:", "rule_reference:", "relief_clauses:"):
            assert required_key in text
        if skill_name != "section-12a-registration-form-10a-draft":
            assert "ground_clauses:" in text

    itat_text = (SKILLS_DIR / "itat-appeal-form-36-draft" / "SKILL.md").read_text(encoding="utf-8")
    assert "Section 253(1)(c)" in itat_text
    assert "Section 253(1)(d)" in itat_text

    s263_text = (SKILLS_DIR / "section-263-revision-objection-draft" / "SKILL.md").read_text(encoding="utf-8")
    assert "Section 253(1)(c)" in s263_text
    assert "Section 253(1)(b)" not in s263_text

    s148a_text = (SKILLS_DIR / "section-148a-reopening-objection-draft" / "SKILL.md").read_text(encoding="utf-8")
    assert "Finance (No. 2) Act 2024" in s148a_text
    assert "10 years" in s148a_text
    assert "six-year" not in s148a_text
    assert "Section 149(1)(c)" not in s148a_text
    assert "pre-01-04-2021 Section 148 notices issued" not in s148a_text

    s12a_text = (SKILLS_DIR / "section-12a-registration-form-10a-draft" / "SKILL.md").read_text(encoding="utf-8")
    assert "Form 10AB" in s12a_text
    assert "Section 12AB(1)(a)(i)" not in s12a_text

    s264_text = (SKILLS_DIR / "section-264-revision-application-draft" / "SKILL.md").read_text(encoding="utf-8")
    assert "Section 264(5)" in s264_text
    assert "Section 264(1)" in s264_text
    assert "Section 264(7)" not in s264_text

    s201_text = (SKILLS_DIR / "section-201-tds-default-reply-draft" / "SKILL.md").read_text(encoding="utf-8")
    assert "Finance (No. 2) Act 2024" in s201_text
    assert "6 years" in s201_text

    s270a_text = (SKILLS_DIR / "section-271-270a-penalty-reply-draft" / "SKILL.md").read_text(encoding="utf-8")
    assert "Section 270A(6)(a)–(e)" in s270a_text
    assert "≤ 10%" not in s270a_text
    assert "(f) on which tax has been paid" not in s270a_text

    drp_text = (SKILLS_DIR / "section-144c-drp-objection-draft" / "SKILL.md").read_text(encoding="utf-8")
    assert "Rule 4 of the Income-tax (Dispute Resolution Panel) Rules, 2009" in drp_text
    assert "44CA" not in drp_text


def test_no_false_privacy_promises() -> None:
    """Core user-facing docs and shared skills make no false privacy promises."""
    for rel_path in (
        "README.md",
        "README_GEMINI.md",
        "PRIVACY.md",
        "GEMINI.md",
        "skills/_drafting_common/SKILL.md",
    ):
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8").lower()
        for banned in (
            "never leaves your machine",
            "cloud llm vendors never see",
            "llm-blind",
            "zero data egress",
        ):
            assert banned not in text, f"Found {banned!r} in {rel_path}"
