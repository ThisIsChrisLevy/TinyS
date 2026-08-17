from markupsafe import Markup

from ui.rendering import render_snippet_html


def test_converts_markers_to_mark_tags():
    assert str(render_snippet_html("hello **world** foo")) == "hello <mark>world</mark> foo"


def test_escapes_html_outside_markers():
    result = str(render_snippet_html("<script>alert(1)</script> **safe**"))
    assert "<script>" not in result
    assert "&lt;script&gt;" in result
    assert "<mark>safe</mark>" in result


def test_escapes_html_inside_markers_too():
    result = str(render_snippet_html("**<script>alert(1)</script>**"))
    assert result == "<mark>&lt;script&gt;alert(1)&lt;/script&gt;</mark>"


def test_no_markers_returns_escaped_text_unchanged():
    assert str(render_snippet_html("plain text")) == "plain text"


def test_returns_markup_safe_instance():
    assert isinstance(render_snippet_html("**x**"), Markup)
