from indexer.text_extract import extract_text


def test_extracts_title_and_body_text():
    html = "<html><head><title>My Page</title></head><body><p>Hello world</p></body></html>"
    title, text = extract_text(html)
    assert title == "My Page"
    assert text == "Hello world"


def test_strips_script_and_style_content():
    html = """
        <html><head><title>T</title><style>.x{color:red}</style></head>
        <body><script>var x = 1;</script><p>Real content</p></body></html>
    """
    _, text = extract_text(html)
    assert "color" not in text
    assert "var x" not in text
    assert "Real content" in text


def test_strips_nav_header_footer_aside_boilerplate():
    html = """
        <html><body>
            <nav>Home About Contact</nav>
            <header>Site Title</header>
            <p>The actual article content.</p>
            <aside>Related links</aside>
            <footer>Copyright 2026</footer>
        </body></html>
    """
    _, text = extract_text(html)
    assert text == "The actual article content."


def test_missing_title_returns_none():
    html = "<html><body><p>No title here</p></body></html>"
    title, _ = extract_text(html)
    assert title is None


def test_collapses_whitespace():
    html = "<html><body><p>Hello\n\n   World</p>\n<p>Second   line</p></body></html>"
    _, text = extract_text(html)
    assert text == "Hello World Second line"


def test_handles_fragment_without_html_wrapper():
    title, text = extract_text("<p>just a fragment</p>")
    assert title is None
    assert text == "just a fragment"


def test_empty_html():
    title, text = extract_text("")
    assert title is None
    assert text == ""
