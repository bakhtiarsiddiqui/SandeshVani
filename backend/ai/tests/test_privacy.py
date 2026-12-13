from ai.privacy import (
    classify_sensitive,
    contains_direct_identifier,
    mask_direct_identifiers,
)


def test_redacts_recognized_direct_identifiers() -> None:
    value = "Contact ana@example.com or +91 98765 43210; token=secret-value"
    assert contains_direct_identifier(value)
    masked = mask_direct_identifiers(value)
    assert "ana@example.com" not in masked
    assert "98765" not in masked
    assert "secret-value" not in masked


def test_explicit_authorized_classification_override() -> None:
    assert classify_sensitive("ordinary text", authorized_override=True)
    assert not classify_sensitive("ana@example.com", authorized_override=False)
