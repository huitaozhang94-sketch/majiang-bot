import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

import launch_robot as launcher
from win32com.propsys import propsys, pscon


class TaskbarEntryTests(unittest.TestCase):
    def test_missing_optional_pywin32_does_not_prevent_panel_restore(self):
        desktop = launcher.WindowsDesktop.__new__(launcher.WindowsDesktop)
        desktop.user = Mock()
        desktop.user.GetForegroundWindow.return_value = 0
        desktop.kernel = Mock()
        with patch.object(launcher, 'configure_taskbar_entry', side_effect=ImportError('pywin32')):
            desktop.restore_panel(123)
        desktop.user.SetForegroundWindow.assert_called_once_with(123)
        desktop.user.ShowWindow.assert_any_call(123, 9)

    def test_repin_routes_to_unified_launcher_with_matching_app_id(self):
        store = propsys.PSCreateMemoryPropertyStore(propsys.IID_IPropertyStore)
        python = Path(r'C:\Program Files\Python312\python.exe')
        with patch.object(propsys, 'SHGetPropertyStoreForWindow', return_value=store), \
             patch.object(launcher, 'find_python', return_value=python), \
             patch.object(Path, 'is_file', return_value=True):
            launcher.configure_taskbar_entry(123)
        self.assertEqual(store.GetValue(pscon.PKEY_AppUserModel_ID).GetValue(),
                         'MahjongAI.NativeControlPanel')
        command = store.GetValue(pscon.PKEY_AppUserModel_RelaunchCommand).GetValue()
        self.assertEqual(command, subprocess.list2cmdline([
            str(python.with_name('pythonw.exe')), str(launcher.HERE / 'launch_robot.py')]))
        self.assertEqual(store.GetValue(pscon.PKEY_AppUserModel_RelaunchDisplayNameResource).GetValue(),
                         launcher.PANEL_TITLE)
        self.assertNotIn(str(launcher.BOT_EXE), command)


if __name__ == '__main__':
    unittest.main()
