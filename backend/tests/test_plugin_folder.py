"""The folder Hermes loads the payment tools from, on a disk that outlives each version of the server."""

import shutil

from app.hermes_runtime import PLUGIN_SRC, prepare_environment


def test_an_older_copy_under_another_name_goes_and_other_plugins_stay(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.setenv("HERMES_WRITE_SAFE_ROOT", str(tmp_path))
    plugins = tmp_path / "plugins"
    shutil.copytree(PLUGIN_SRC, plugins / "an-older-name")
    (plugins / "somebody-elses").mkdir()
    (plugins / "somebody-elses" / "plugin.yaml").write_text("name: somebody-elses\ndescription: Something else.\n", encoding="utf-8")
    (plugins / "a-folder").mkdir()
    (plugins / "a-file.txt").write_text("not a plugin", encoding="utf-8")
    for _ in range(2):  # Also when there is nothing left to remove.
        prepare_environment()
        assert sorted(path.name for path in plugins.iterdir()) == sorted(["a-file.txt", "a-folder", "somebody-elses", PLUGIN_SRC.name])
    assert (plugins / PLUGIN_SRC.name / "plugin.yaml").read_text(encoding="utf-8").startswith(f"name: {PLUGIN_SRC.name}")


def test_the_config_names_the_folder_that_is_there(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.setenv("HERMES_WRITE_SAFE_ROOT", str(tmp_path))
    config = (prepare_environment() / "config.yaml").read_text(encoding="utf-8")
    assert f"    - {PLUGIN_SRC.name}\n" in config and f"  cli: [{PLUGIN_SRC.name}]\n" in config
