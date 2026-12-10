"""Tests for P2P sharing: framing/encryption, auth, file transfer and a real loopback session."""
import hashlib
import json
import socket
import time

import pytest

import p2p_sharing as p2p
from p2p_sharing import P2PTerminalSharing, generate_auth_code, normalize_auth_code

pytestmark = pytest.mark.skipif(not p2p.CRYPTO_AVAILABLE, reason="cryptography not installed")


@pytest.fixture
def node(in_tmp_dir):
    n = P2PTerminalSharing()
    n.my_name = "tester"
    return n


def wait_for(predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# --------------------------------------------------------------------- unit: auth codes
def test_auth_code_format_and_randomness():
    codes = {generate_auth_code() for _ in range(200)}
    assert len(codes) == 200
    for code in codes:
        assert len(code) == 9 and code[4] == "-"
        assert set(code.replace("-", "")) <= set(p2p.AUTH_CODE_ALPHABET)


def test_auth_code_normalization_is_forgiving():
    assert normalize_auth_code("k7qm-3xrp") == normalize_auth_code("K7QM3XRP")


# --------------------------------------------------------------------- unit: framing
def test_plain_framing_roundtrip(node):
    data = node._pack({"type": "message", "text": "hi"})
    assert json.loads(data) == {"type": "message", "text": "hi"}
    assert node._unpack(data.strip()) == {"type": "message", "text": "hi"}


def test_encrypted_framing_hides_content(node):
    node.enable_encryption("random")
    data = node._pack({"type": "message", "text": "secret-token-123"})
    assert b"secret-token-123" not in data
    assert set(json.loads(data)) == {"enc"}
    assert node._unpack(data.strip())["text"] == "secret-token-123"


def test_encryption_rejects_plaintext_and_wrong_key(node, in_tmp_dir):
    node.enable_encryption("random")
    # Plaintext injection is refused when encryption is on
    assert node._unpack(json.dumps({"type": "command", "command": "evil"})) is None
    # ...except handshake errors, which are informational only
    assert node._unpack(json.dumps({"type": "auth_failed"}))["type"] == "auth_failed"

    other = P2PTerminalSharing()
    other.enable_encryption("random")  # different key
    assert other._unpack(node._pack({"type": "message"}).strip()) is None


def test_password_keys_match_on_both_sides(in_tmp_dir):
    a, b = P2PTerminalSharing(), P2PTerminalSharing()
    a.enable_encryption("correct horse battery")
    b.enable_encryption("correct horse battery")
    assert b._unpack(a._pack({"type": "message", "text": "x"}).strip())["text"] == "x"
    assert "correct" not in a.encryption_key_display


# --------------------------------------------------------------------- unit: transfers
def test_append_chunk_rejects_overflow_and_handles_empty(node):
    import base64
    node.file_transfer_progress["f1"] = {"filename": "a", "filesize": 3, "received": 0, "data": b"", "sender": "x"}
    t = node.file_transfer_progress["f1"]
    assert node._append_chunk("f1", t, base64.b64encode(b"abc").decode())
    assert not node._append_chunk("f1", t, base64.b64encode(b"d").decode())
    assert "f1" not in node.file_transfer_progress

    node.file_transfer_progress["f2"] = {"filename": "e", "filesize": 0, "received": 0, "data": b"", "sender": "x"}
    assert node._append_chunk("f2", node.file_transfer_progress["f2"], "")  # empty file: no ZeroDivisionError


def test_append_chunk_rejects_corrupt_base64(node):
    node.file_transfer_progress["f"] = {"filename": "a", "filesize": 10, "received": 0, "data": b"", "sender": "x"}
    assert not node._append_chunk("f", node.file_transfer_progress["f"], "!!!not base64!!!")


@pytest.mark.parametrize("name, expected", [
    ("../../etc/passwd", "passwd"), ("..\\..\\boot.ini", "boot.ini"), ("CON.txt", "blocked_CON.txt"), ("", "unnamed_file"),
])
def test_sanitize_filename(node, name, expected):
    assert node._sanitize_filename(name) == expected


def test_ban_expires(node, monkeypatch):
    node.banned_ips["1.2.3.4"] = time.time() - 1
    assert not node._is_banned("1.2.3.4")
    node.banned_ips["1.2.3.4"] = time.time() + 60
    assert node._is_banned("1.2.3.4")


# --------------------------------------------------------------------- integration: real sockets
@pytest.fixture
def host(in_tmp_dir, monkeypatch):
    monkeypatch.setattr(P2PTerminalSharing, "BIND_HOST", "127.0.0.1")
    h = P2PTerminalSharing()
    yield h
    h.end_session()


def start_host(h, encrypt_mode=None):
    if encrypt_mode:
        h.enable_encryption(encrypt_mode)
    port = free_port()
    result = h.start_sharing_session(port=port, host_name="HostUser")
    assert result["success"], result
    return port


def make_helper(key=None):
    hp = P2PTerminalSharing()
    hp.enable_encryption("off")
    if key:
        hp.enable_encryption(f"key:{key.decode()}")
    return hp


@pytest.mark.parametrize("encrypted", [False, True])
def test_full_session_chat_command_and_file(host, in_tmp_dir, encrypted):
    port = start_host(host, "random" if encrypted else None)
    helper = make_helper(host.encryption_key if encrypted else None)
    try:
        res = helper.connect_to_session(f"127.0.0.1:{port}", my_name="Alice", auth_code=host.auth_code.lower())
        assert res["success"], res
        assert wait_for(lambda: len(host.clients) == 1)

        # chat helper -> host
        helper.send_message("hello host")
        assert wait_for(lambda: any(m["text"] == "hello host" for m in host.chat_messages))

        # command needs host approval
        helper.send_command("echo hi")
        assert wait_for(lambda: host.get_pending_count() == 1)
        assert host.approve_pending(True) == "echo hi"

        # file helper -> host, including a multi-chunk file and an empty file
        big = in_tmp_dir / "big.bin"
        big.write_bytes(bytes(range(256)) * 1000)  # 256 KB -> several chunks
        empty = in_tmp_dir / "empty.txt"
        empty.write_bytes(b"")
        assert helper.send_file(str(big))["success"]
        assert helper.send_file(str(empty))["success"]
        assert wait_for(lambda: host.get_pending_files_count() == 2, timeout=10)

        save_dir = in_tmp_dir / "received"
        save_dir.mkdir()
        saved_big = host.accept_file(str(save_dir))
        saved_empty = host.accept_file(str(save_dir))
        assert saved_big["success"] and saved_empty["success"]
        with open(saved_big["path"], "rb") as f:
            assert hashlib.md5(f.read()).hexdigest() == hashlib.md5(big.read_bytes()).hexdigest()
        assert open(saved_empty["path"], "rb").read() == b""

        # file host -> helper
        assert host.send_file(str(big), "Alice")["success"]
        assert wait_for(lambda: helper.get_pending_files_count() == 1, timeout=10)

        # helper still connected (no crash on empty file / big file)
        assert len(host.clients) == 1
    finally:
        helper.end_session()

    # disconnect is handled without deadlocking the host
    assert wait_for(lambda: len(host.clients) == 0)
    assert host.client_lock.acquire(timeout=2)
    host.client_lock.release()


def test_traffic_is_actually_encrypted_on_the_wire(host):
    port = start_host(host, "random")
    raw = socket.create_connection(("127.0.0.1", port))
    try:
        # A plaintext hello (even with the right code) is refused when encryption is on
        raw.sendall((json.dumps({"type": "hello", "name": "x", "auth_code": host.auth_code}) + "\n").encode())
        reply = json.loads(raw.makefile().readline())
        assert reply["type"] == "encryption_error"
        assert host.clients == {}
    finally:
        raw.close()


def test_wrong_auth_code_rejected_then_banned(host):
    port = start_host(host)
    for _ in range(host.max_failed_attempts):
        helper = make_helper()
        res = helper.connect_to_session(f"127.0.0.1:{port}", my_name="Mallory", auth_code="AAAA-AAAA")
        assert not res["success"]
    assert host._is_banned("127.0.0.1")

    # even the right code is refused while banned...
    helper = make_helper()
    assert not helper.connect_to_session(f"127.0.0.1:{port}", my_name="Bob", auth_code=host.auth_code)["success"]

    # ...and works again after an unban
    host.unban_ip("all")
    helper = make_helper()
    try:
        assert helper.connect_to_session(f"127.0.0.1:{port}", my_name="Bob", auth_code=host.auth_code)["success"]
    finally:
        helper.end_session()


def test_wrong_encryption_key_rejected(host):
    port = start_host(host, "random")
    helper = make_helper()
    helper.enable_encryption("random")  # different key
    res = helper.connect_to_session(f"127.0.0.1:{port}", my_name="Eve", auth_code=host.auth_code)
    assert not res["success"]
    assert "key" in res["error"].lower() or "encryption" in res["error"].lower()
    assert host.clients == {}
