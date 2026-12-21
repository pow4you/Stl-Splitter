import logging
from pathlib import Path
import pytest

from stlsplit import cli
from stlsplit.splitter import CutError


def test_parse_args_maps_flags():
    cfg = cli.parse_args(["part.stl", "--axis", "x", "--peg", "5", "--tol", "0.2", "-q"])
    assert cfg.input_path == Path("part.stl")
    assert cfg.axis == "x"
    assert cfg.peg_width == 5.0
    assert cfg.tolerance == 0.2
    assert cfg.quiet is True


def test_parse_args_rejects_scale_and_fit_mm_together():
    with pytest.raises(SystemExit):
        cli.parse_args(["part.stl", "--scale", "2", "--fit-mm", "100"])


def test_configure_logging_quiet_and_idempotent():
    loud = cli.configure_logging(quiet=False)
    assert loud.level == logging.INFO
    assert len(loud.handlers) == 1
    assert loud.propagate is False

    loud_again = cli.configure_logging(quiet=False)
    assert len(loud_again.handlers) == 1

    silent = cli.configure_logging(quiet=True)
    assert silent.isEnabledFor(logging.WARNING) is False
    assert silent.isEnabledFor(logging.INFO) is False


@pytest.mark.parametrize(
    "exc",
    [CutError("missed model"), FileNotFoundError("no such file"), PermissionError("denied")],
)
def test_main_exits_cleanly_on_expected_errors(monkeypatch, exc):
    class FailingPipeline:
        def __init__(self, cfg):
            pass

        def run(self):
            raise exc

    monkeypatch.setattr(cli, "SplitPipeline", FailingPipeline)
    with pytest.raises(SystemExit, match="error:"):
        cli.main(["part.stl"])
