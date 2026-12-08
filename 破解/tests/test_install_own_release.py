from types import SimpleNamespace

from live_advice.install_own_release import has_service_port


def connection(port, status, remote=()):
    return SimpleNamespace(laddr=SimpleNamespace(port=port), status=status, raddr=remote)


def test_windows_bound_socket_requires_live_port_and_no_remote_endpoint():
    assert has_service_port([connection(8100, 'NONE')])
    assert has_service_port([connection(8100, 'LISTEN')])
    assert not has_service_port([connection(8101, 'NONE')])
    assert not has_service_port([connection(8100, 'ESTABLISHED', ('127.0.0.1', 12345))])
    assert not has_service_port([connection(8100, 'NONE', ('127.0.0.1', 12345))])
