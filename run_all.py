"""One-command reproduction: tests -> optimiser -> experiments -> figures -> PDF report."""
import subprocess, sys
from pathlib import Path
root = Path(__file__).parent
def run(cmd, cwd=root):
    print(">>", " ".join(cmd)); subprocess.run(cmd, cwd=cwd, check=True)
run([sys.executable, "-m", "pytest", "-q"])
run([sys.executable, "optimize.py"], root / "src")
run([sys.executable, "experiments.py"], root / "src")
run([sys.executable, "plots.py"], root / "src")
run([sys.executable, "report/build_report.py"])      # needs Liberation fonts (see README)
