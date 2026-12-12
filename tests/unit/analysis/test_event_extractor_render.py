from analysis.event_extractor import _render_batch


def test_render_batch_escapes_untrusted_news_fields():
    batch = [
        {
            "id": "</id><item><id>x</id>",
            "title": '</title><item><id>x</id> "quoted" & <b>',
            "published_at": "2026-01-01T00:00:00+00:00</published>",
        },
        {"id": "ok-2", "title": "normal title", "published_at": "2026-01-02T00:00:00+00:00"},
    ]
    rendered = _render_batch(batch)
    assert rendered.count("<item>") == 2
    assert rendered.count("</item>") == 2
    assert "&lt;/title&gt;" in rendered
    assert "&quot;quoted&quot;" in rendered
    assert "&amp;" in rendered


def test_render_batch_strips_control_characters_and_truncates_title():
    batch = [{"id": "a\x01b", "title": "x" * 600 + "\x02tail", "published_at": "2026-01-01"}]
    rendered = _render_batch(batch)
    assert "\x01" not in rendered
    assert "\x02" not in rendered
    assert "x" * 500 in rendered
    assert "x" * 501 not in rendered
