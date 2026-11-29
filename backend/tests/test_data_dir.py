"""Start mit einem Datenordner, in den ABW nicht schreiben darf (von Docker als root angelegt)."""
import os

import pytest

from abw import api, config


@pytest.mark.skipif(os.getuid() == 0, reason="root darf überall schreiben")
def test_start_ohne_schreibrecht_nennt_den_ordner(tmp_path, monkeypatch):
    locked = tmp_path / "data"
    locked.mkdir()
    locked.chmod(0o555)
    monkeypatch.setattr(config, "DATA_DIR", locked)
    try:
        with pytest.raises(RuntimeError, match="cannot write to .*data"):
            api.startup()
    finally:
        locked.chmod(0o755)
