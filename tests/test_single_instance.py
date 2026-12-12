"""Only one DeskGet runs on a data folder, even while the first one is too busy to answer."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

HOLD = """
import sys, time
sys.path.insert(0, %r)
from app import system
print("got" if system.single_instance_lock() else "busy", flush=True)
time.sleep(float(sys.argv[1]))
""" % ROOT


def _start(home, seconds):
    env = dict(os.environ, DESKDM_HOME=str(home))
    return subprocess.Popen([sys.executable, "-c", HOLD, str(seconds)], env=env,
                            stdout=subprocess.PIPE, text=True)


def test_second_copy_is_refused_until_the_first_ends(tmp_path):
    first = _start(tmp_path, 5)
    assert first.stdout.readline().strip() == "got"
    second = _start(tmp_path, 0)
    assert second.stdout.readline().strip() == "busy"
    second.wait(10)
    first.kill()
    first.wait(10)
    third = _start(tmp_path, 0)
    assert third.stdout.readline().strip() == "got"     # freed when the first process ended
    third.wait(10)


def test_other_data_folders_are_separate(tmp_path):
    a = _start(tmp_path / "a", 3)
    b = _start(tmp_path / "b", 0)
    try:
        assert a.stdout.readline().strip() == "got"
        assert b.stdout.readline().strip() == "got"
    finally:
        a.kill(); a.wait(10); b.wait(10)
