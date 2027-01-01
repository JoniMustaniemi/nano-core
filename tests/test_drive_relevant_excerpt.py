from __future__ import annotations

from app.integrations.google_drive.relevant_excerpt import narrow_relevant_excerpt


def test_narrow_relevant_excerpt_finds_name_and_salary_lines() -> None:
    body = "\n".join(
        [
            "Header row",
            "Name | Salary",
            "Alice | 4000",
            "Joni Virtanen | 5200",
            "Bob | 4100",
            "Footer notes about the office.",
        ]
    )
    filler = "Unrelated budget section.\n" * 40
    body = filler + body + "\n" + filler
    excerpt = narrow_relevant_excerpt(body, "paljonko on jonin palkka", max_chars=500)
    assert "Joni" in excerpt
    assert "5200" in excerpt
    assert len(excerpt) <= 500
