Windows x64 native GUI launcher (Jul-Transcripts 1.2.1).
The native source is launcher/native/launcher.c and launcher/native/launcher.ld.
Build script: tools/build_windows_launcher.py (GCC x86-64, GNU ld and Pillow).
This executable searches the existing .venv first, then pythonw.exe, pyw.exe,
python.exe and py.exe on the Windows search path, launching the existing .pyw
entry point without a console. It never installs Python or edits PATH.
If no Python is found, it displays an error dialog. The graphical Python
bootstrap then manages the local environment and pinned dependencies.
The executable is unsigned. Native loading has been structurally validated;
Windows runtime testing is still required.
