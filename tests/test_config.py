import pytest

from hpsa_finder.config import find_config, load_settings


def test_defaults_have_no_origin():
    s = load_settings(None)
    assert s.origin is None and s.min_score == 21 and s.weights.hpsa == 30


def test_load_toml(tmp_path, examples):
    s = load_settings(examples / "hpsa-finder.toml")
    assert s.origin == "60601" and s.discipline == "primary-care" and s.weights.distance_zero_at == 100
    p = tmp_path / "c.toml"
    p.write_text('origin = 90210\nmin-score = 18\nstates = ["CA"]\n[weights]\nhpsa = 40\n')
    s = load_settings(p)
    assert s.origin == "90210" and s.min_score == 18 and s.states == ["CA"] and s.weights.hpsa == 40


def test_unknown_keys_rejected(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text("orgin = '1'\n")
    with pytest.raises(ValueError, match="Unknown config key"):
        load_settings(p)
    p.write_text("[weights]\nnope = 1\n")
    with pytest.raises(ValueError, match="weights"):
        load_settings(p)


def test_find_config(tmp_path):
    assert find_config(cwd=tmp_path) is None
    (tmp_path / "hpsa-finder.toml").write_text("")
    assert find_config(cwd=tmp_path).name == "hpsa-finder.toml"
    with pytest.raises(FileNotFoundError):
        find_config("missing.toml")
