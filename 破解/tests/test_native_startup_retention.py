"""Startup must preserve screenshots without weakening endpoint protection."""
import importlib
import os
from pathlib import Path
import pytest


def retention():
    return importlib.import_module('native_ui.native_startup_retention')


def test_import_keeps_old_screenshots_and_retains_original_module_api(tmp_path):
    root=tmp_path/'bot';pictures=root/'data/screenshots';pictures.mkdir(parents=True)
    old=pictures/'20200101_000000.jpg';old.write_bytes(b'photo')
    logs=root/'logs';logs.mkdir();log=logs/'old.log';log.write_bytes(b'log')
    original_remove,original_unlink=os.remove,os.unlink
    module=object()
    def importer(name):
        assert name=='utils.game_screenshot'
        os.remove(old)
        os.remove(log)
        return module
    result=retention().install(root=root,importer=importer)
    assert result['module'] is module and result['retained_files']==1
    assert old.read_bytes()==b'photo' and not log.exists()
    assert os.remove is original_remove and os.unlink is original_unlink


def test_path_unlink_and_internal_screenshot_directory_are_also_preserved(tmp_path):
    root=tmp_path/'bot';pictures=root/'_internal/data/screenshots';pictures.mkdir(parents=True)
    old=pictures/'20200101_000000.png';old.write_bytes(b'photo')
    result=retention().install(root=root,importer=lambda name:old.unlink())
    assert old.exists() and result['retained_files']==1


def test_import_error_restores_process_file_functions(tmp_path):
    old=(os.remove,os.unlink)
    def fail(name):raise RuntimeError('test import failure')
    with pytest.raises(RuntimeError,match='test import failure'):
        retention().install(root=tmp_path,importer=fail)
    assert (os.remove,os.unlink)==old


def test_frozen_direct_entry_disables_disk_capture_once(tmp_path,monkeypatch):
    import sys
    monkeypatch.setattr(sys,'frozen',True,raising=False)
    monkeypatch.setattr(sys,'argv',['WeileMahjongBot.exe'])
    retention().install(root=tmp_path,importer=lambda name:None)
    retention().install(root=tmp_path,importer=lambda name:None)
    assert sys.argv.count('--no-save-capture')==1
