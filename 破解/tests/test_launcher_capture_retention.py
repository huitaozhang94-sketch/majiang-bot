"""Keep in-memory recognition, disable the original automatic capture folder."""
from unittest.mock import patch
import launch_robot as L


def test_normal_launcher_disables_per_frame_disk_capture():
    with patch.object(L.subprocess,'Popen') as popen,patch.object(L.Path,'is_file',return_value=True):
        L.WindowsDesktop.start_bot(None)
    args=popen.call_args.args[0]
    assert '--no-save-capture' in args
    assert '--remote-decide' in args and '--mode' in args and args[args.index('--mode')+1]=='window'
    assert '--no-session-grab' in args and '--no-collect-mismatch' in args
