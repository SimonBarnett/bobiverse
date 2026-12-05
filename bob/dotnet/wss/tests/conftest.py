import os
from pathlib import Path

sdk = Path(r"D:/dotnet/dotnet.exe")
if sdk.is_file():
    os.environ["PATH"] = str(sdk.parent) + os.pathsep + os.environ.get("PATH", "")
