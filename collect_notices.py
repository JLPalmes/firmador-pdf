"""Include the license notices supplied by the frozen application's dependencies."""

from importlib.metadata import distributions
from pathlib import Path
import shutil
import sys
import sysconfig


def collect_notices(output):
    output.mkdir(parents=True, exist_ok=True)
    for distribution in distributions():
        name = distribution.metadata["Name"]
        for entry in distribution.files or ():
            if not any(part.lower().startswith(("license", "copying", "notice", "build_licenses"))
                       for part in entry.parts):
                continue
            source = distribution.locate_file(entry)
            if source.is_file():
                target = output / name / entry.name
                target.parent.mkdir(exist_ok=True)
                shutil.copyfile(source, target)
    for source in (Path(sys.base_prefix) / "LICENSE.txt",
                   Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"):
        if source.is_file():
            shutil.copyfile(source, output / "Python-LICENSE.txt")
            break
    import tkinter
    tcl = tkinter.Tcl()
    libraries = Path(tcl.eval("info library")).parent
    for folder in libraries.glob("t[ck][0-9]*"):
        for source in folder.glob("license*"):
            if source.is_file():
                shutil.copyfile(source, output / f"{folder.name}-{source.name}")


if __name__ == "__main__":
    collect_notices(Path(sys.argv[1]))
