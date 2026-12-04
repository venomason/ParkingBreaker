"""Make policy fingerprints stable over rendering noise and sensitive to customer copy."""

import pytest
from saugus_disclosures import fingerprint


def test_rendering_whitespace_and_next_scripts_do_not_change_the_fingerprint():
    first = """<main><h1>Privacy Policy</h1>
        <p>One <b>sentence</b> with&nbsp;spaces.</p>
        <script>console.log('prefetch')</script>
        <p>Contact <a href="mailto:support@example.test">support</a>.</p>
    </main>"""
    second = """<header>Unrelated site header</header><main class="access-shell">
        <h1>Privacy Policy</h1><p>One sentence with spaces.</p>
        <p>Contact <a href="mailto:support@example.test">support</a>.</p>
        <template>Different script payload</template>
    </main><footer>Unrelated footer</footer>"""
    digest = fingerprint(first, "Privacy Policy")
    assert fingerprint(second, "Privacy Policy") == digest
    assert fingerprint(second.replace("spaces", "a date"), "Privacy Policy") != digest
    assert (
        fingerprint(second.replace("support@", "different@"), "Privacy Policy")
        != digest
    )


@pytest.mark.parametrize(
    "body",
    [
        "<h1>Privacy Policy</h1><p>Body.</p>",
        "<main><h1>Privacy Policy</h1><p>Body.</p>",
        "<main><h1>Privacy Policy</h1><p>Body.</p></main><main>Duplicate</main>",
        "<main><h1>Access Denied</h1><p>Body.</p></main>",
    ],
)
def test_incomplete_or_wrong_page_is_not_accepted(body):
    with pytest.raises(ValueError, match="complete server-rendered"):
        fingerprint(body, "Privacy Policy")
