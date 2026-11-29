"""메인 스레드 초기화 중에만 연결하는 로딩 화면 갱신 지점."""
from contextlib import contextmanager

_callback = None


class LoadingCancelled(RuntimeError):
    """창 닫기 요청으로 준비를 중단한다. 자산 로드 실패와 구분한다."""


def checkpoint(message=None):
    if _callback is not None:
        _callback(message)


@contextmanager
def report_to(callback):
    global _callback
    previous = _callback
    _callback = callback
    try:
        yield
    finally:
        _callback = previous
