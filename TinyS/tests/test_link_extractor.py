from crawler.link_extractor import extract_links


def test_extracts_and_resolves_relative_links():
    html = '<html><body><a href="/a">A</a> <a href="b">B</a></body></html>'
    links = extract_links(html, base_url="https://example.com/dir/")
    assert links == ["https://example.com/a", "https://example.com/dir/b"]


def test_filters_out_non_http_schemes():
    html = """
        <a href="mailto:me@example.com">mail</a>
        <a href="javascript:void(0)">js</a>
        <a href="tel:+1234567890">tel</a>
        <a href="/ok">ok</a>
    """
    links = extract_links(html, base_url="https://example.com/")
    assert links == ["https://example.com/ok"]


def test_ignores_anchors_without_href():
    html = '<a name="anchor">no href</a><a href="/ok">ok</a>'
    assert extract_links(html, base_url="https://example.com/") == ["https://example.com/ok"]


def test_dedups_repeated_links_within_a_page():
    html = '<a href="/a">1</a><a href="/a">2</a><a href="/a#frag">3</a>'
    assert extract_links(html, base_url="https://example.com/") == ["https://example.com/a"]


def test_links_are_normalized():
    html = '<a href="HTTP://EXAMPLE.com:80/Path?b=2&a=1#frag">x</a>'
    links = extract_links(html, base_url="https://example.com/")
    assert links == ["http://example.com/Path?a=1&b=2"]
