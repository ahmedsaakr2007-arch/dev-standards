"""Tests for crypto_std.py.

Run from the project root:  python -m pytest python/test_crypto_std.py -q

The tests that matter most are the ones that fail if the protection is removed:
a stored value that contains the plaintext, a changed byte that is accepted, a
second encryption that repeats the first, a token stored as itself.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import crypto_std as cs


@pytest.fixture()
def ring():
    return cs.Keyring([cs.decode_key(cs.new_key())])


def test_text_round_trip(ring):
    sealed = ring.encrypt("موعد مع الدكتور", aad="appointments:7:note")
    assert sealed.startswith(cs.ENVELOPE)
    assert "موعد" not in sealed
    assert ring.decrypt(sealed, aad="appointments:7:note") == "موعد مع الدكتور"


def test_bytes_round_trip(ring):
    blob = bytes(range(256)) * 8
    sealed = ring.encrypt(blob, aad="messages:1:image")
    assert ring.decrypt_bytes(sealed, aad="messages:1:image") == blob


def test_same_plaintext_seals_differently(ring):
    a = ring.encrypt("same", aad="x")
    b = ring.encrypt("same", aad="x")
    assert a != b


def test_one_changed_byte_is_refused(ring):
    sealed = ring.encrypt("transfer 100", aad="orders:3:total")
    head, body = sealed.rsplit(":", 1)
    raw = bytearray(cs._b64d(body))
    raw[-1] ^= 0x01
    broken = head + ":" + cs._b64e(bytes(raw))
    with pytest.raises(cs.TamperedValue):
        ring.decrypt(broken, aad="orders:3:total")


def test_value_moved_to_another_row_is_refused(ring):
    sealed = ring.encrypt("note for row 1", aad="visits:1:plan")
    with pytest.raises(cs.TamperedValue):
        ring.decrypt(sealed, aad="visits:2:plan")


def test_another_key_cannot_read_it(ring):
    sealed = ring.encrypt("secret", aad="x")
    other = cs.Keyring([cs.decode_key(cs.new_key())])
    with pytest.raises(cs.TamperedValue):
        other.decrypt(sealed, aad="x")


def test_old_key_still_reads_after_rotation():
    old = cs.decode_key(cs.new_key())
    new = cs.decode_key(cs.new_key())
    sealed = cs.Keyring([old]).encrypt("written before rotation", aad="x")
    rotated = cs.Keyring([new, old])
    assert rotated.decrypt(sealed, aad="x") == "written before rotation"
    assert cs.Keyring([new]).encrypt("after", aad="x").startswith(cs.ENVELOPE + rotated.kid)


def test_plaintext_row_from_before_migration_is_readable(ring):
    assert ring.decrypt("written before we encrypted", aad="x") == "written before we encrypted"


def test_keyfile_is_private_and_stable(tmp_path):
    path = str(tmp_path / "app.key")
    first, source = cs.load_keyring("NO_SUCH_VAR_HERE", path)
    assert "created now" in source
    assert oct(os.stat(path).st_mode & 0o777) == "0o600"
    second, _ = cs.load_keyring("NO_SUCH_VAR_HERE", path)
    assert second.decrypt(first.encrypt("hello", aad="x"), aad="x") == "hello"


def test_environment_key_wins_over_keyfile(tmp_path, monkeypatch):
    path = str(tmp_path / "app.key")
    cs.load_keyring("APP_KEY", path)
    monkeypatch.setenv("APP_KEY", cs.new_key())
    ring, source = cs.load_keyring("APP_KEY", path)
    assert "environment" in source
    with pytest.raises(cs.TamperedValue):
        cs.load_keyring("APP_KEY", path)[0].decrypt(
            cs.Keyring([cs.decode_key(open(path).read().strip())]).encrypt("x", aad="a"), aad="a")


def test_bad_key_is_rejected():
    with pytest.raises(cs.BadKey):
        cs.decode_key("too-short")
    with pytest.raises(cs.BadKey):
        cs.decode_key("zzzz")


def test_blind_index_is_stable_and_key_dependent():
    one = cs.Keyring([cs.decode_key(cs.new_key())])
    two = cs.Keyring([cs.decode_key(cs.new_key())])
    assert one.blind_index("01023596890") == one.blind_index(" 01023596890 ")
    assert one.blind_index("01023596890") != two.blind_index("01023596890")
    assert "01023596890" not in one.blind_index("01023596890")


def test_token_hash_hides_the_token():
    token = "a-token-a-client-holds"
    stored = cs.token_hash(token)
    assert token not in stored
    assert stored == cs.token_hash(token)
    assert stored != cs.token_hash(token + "x")


def test_password_hash_is_argon2id_and_verifies():
    stored = cs.hash_password("correct horse battery")
    assert stored.startswith("$argon2id$")
    assert "correct horse" not in stored
    assert cs.verify_password(stored, "correct horse battery")
    assert not cs.verify_password(stored, "wrong")
    assert not cs.needs_rehash(stored)


def test_legacy_werkzeug_hash_still_verifies():
    from werkzeug.security import generate_password_hash

    legacy = generate_password_hash("old-account-password")
    assert cs.verify_password(legacy, "old-account-password")
    assert not cs.verify_password(legacy, "nope")
    assert cs.needs_rehash(legacy)


def test_constant_time_eq():
    assert cs.constant_time_eq("abc", "abc")
    assert not cs.constant_time_eq("abc", "abd")
    assert not cs.constant_time_eq("", "a")
