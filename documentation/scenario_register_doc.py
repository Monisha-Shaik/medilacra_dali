"""Render the human-readable scenario register from its single source of truth."""
from .scenarios import ROOT, scenario_catalog


def render_register():
    lines = ["# Controlled clinical scenario register", "",
             "Generated from `config/scenarios/scenario-register.json`. Research-only; not blinded assessment material.", "",
             "| Case | Scenario | Reality | Documentation profile |", "|---|---|---|---|"]
    lines.extend(f"| {c['id']} | {c['title']} | {c['reality_fixture']} | {c['documentation_profile']} |"
                 for c in scenario_catalog().values())
    lines.extend(["", "Deferred: C08 negative evaluation; C10 relabeling.", ""])
    return "\n".join(lines)


if __name__ == "__main__":
    (ROOT / "docs/CLINICAL-SCENARIO-REGISTER.md").write_text(render_register(), encoding="utf-8")
