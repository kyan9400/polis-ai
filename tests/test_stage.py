"""Ограничения для отдельного стенда и рабочей среды."""

from unittest.mock import Mock, patch

from database.seed import prepare


def test_no_sample_accounts(monkeypatch):
    monkeypatch.setenv("POLIS_SEED_DEMO", "0")
    db = Mock()
    with patch("database.seed.secret", return_value="test") as key:
        prepare(db)
    key.assert_called_once_with("web")
    assert db.execute.call_count == 2
