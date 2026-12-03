# Hadoop helper files for Windows

Spark needs `winutils.exe` and `hadoop.dll` to write files on Windows. Without them it stops with `NativeIO$Windows.access0`. They work with PySpark 4.2.0 (Hadoop 3.5).

Copy this folder to `C:\hadoop`, set `HADOOP_HOME=C:\hadoop`, and add `C:\hadoop\bin` to `PATH`. The steps and the SHA256 of both files are in `LOCAL_SETUP.md`.

Not needed on Linux or macOS.
