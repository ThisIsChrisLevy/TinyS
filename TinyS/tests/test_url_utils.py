from crawler.url_utils import extract_domain, normalize_url


def test_extract_domain_lowercases_and_strips_port():
    assert extract_domain("https://Example.COM:8080/path") == "example.com"


def test_extract_domain_no_port():
    assert extract_domain("http://example.com/path") == "example.com"


# -- normalize_url -------------------------------------------------------
# Each case is hand-computed — this function is the frontier's dedup key,
# so a wrong assumption here silently re-crawls the same page forever.


def test_resolves_absolute_relative_path_against_base():
    assert (
        normalize_url("/foo", base="https://example.com/bar/baz")
        == "https://example.com/foo"
    )


def test_resolves_bare_relative_path_against_base():
    assert (
        normalize_url("foo", base="https://example.com/bar/baz")
        == "https://example.com/bar/foo"
    )


def test_resolves_dot_dot_relative_path_against_base():
    assert (
        normalize_url("../foo", base="https://example.com/bar/baz/qux")
        == "https://example.com/bar/foo"
    )


def test_strips_fragment():
    assert normalize_url("https://example.com/page#section") == "https://example.com/page"


def test_lowercases_scheme_and_host_but_not_path():
    assert (
        normalize_url("HTTP://Example.COM/Path/To/Page")
        == "http://example.com/Path/To/Page"
    )


def test_removes_default_http_port():
    assert normalize_url("http://example.com:80/foo") == "http://example.com/foo"


def test_removes_default_https_port():
    assert normalize_url("https://example.com:443/foo") == "https://example.com/foo"


def test_keeps_non_default_port():
    assert normalize_url("http://example.com:8080/foo") == "http://example.com:8080/foo"


def test_sorts_query_parameters():
    assert (
        normalize_url("https://example.com/search?b=2&a=1")
        == "https://example.com/search?a=1&b=2"
    )


def test_empty_path_is_equivalent_to_root():
    assert normalize_url("https://example.com") == "https://example.com/"
    assert normalize_url("https://example.com/") == "https://example.com/"


def test_trailing_slash_on_non_root_path_is_not_collapsed():
    # Deliberate: /foo and /foo/ are frequently different resources on real
    # servers (e.g. a directory index vs. a 404), so we don't merge them.
    assert normalize_url("https://example.com/foo") != normalize_url("https://example.com/foo/")


def test_drops_userinfo_credentials():
    assert normalize_url("http://user:pass@example.com/secret") == "http://example.com/secret"


def test_blank_and_missing_query_value_are_equivalent():
    assert normalize_url("https://example.com/?flag") == normalize_url("https://example.com/?flag=")


def test_combined_normalization():
    assert (
        normalize_url("HTTP://EXAMPLE.com:80/Path?b=2&a=1#section")
        == "http://example.com/Path?a=1&b=2"
    )


def test_normalize_is_idempotent():
    once = normalize_url("HTTP://EXAMPLE.com:80/Path?b=2&a=1#section")
    twice = normalize_url(once)
    assert once == twice
