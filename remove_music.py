"""
Remove music from an MP4 file, keeping only the voice/vocals.
Uses Demucs (Meta's audio source separation model) to isolate vocals.
"""

import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path


def extract_vocals(input_path: str, output_path: str, on_progress=None, on_done=None, on_error=None):
    """
    Extract vocals from a video/audio file.

    Args:
        input_path: Path to the input file.
        output_path: Path for the output file.
        on_progress: Callback for status updates.
        on_done: Callback when complete.
        on_error: Callback on failure.
    """
    try:
        input_file = Path(input_path)
        output_file = Path(output_path)

        if on_progress:
            on_progress("Separating vocals from music (this may take a few minutes)...")

        separator_cmd = [
            sys.executable, "-m", "demucs",
            "--two-stems", "vocals",
            "-n", "htdemucs",
            "-o", "separated",
            str(input_file),
        ]
        print(f"[1/3] Running Demucs on: {input_file.name}")
        print(f"      Command: {' '.join(separator_cmd)}")
        process = subprocess.Popen(
            separator_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            errors="replace",
        )
        for line in process.stdout:
            line = line.rstrip()
            if line:
                print(f"      [demucs] {line}")
                if on_progress:
                    on_progress(line)
        process.wait()
        if process.returncode != 0:
            raise RuntimeError("Demucs failed — see console output above for details.")

        vocals_wav = Path("separated") / "htdemucs" / input_file.stem / "vocals.wav"
        print(f"[2/3] Looking for vocals at: {vocals_wav}")
        if not vocals_wav.exists():
            raise FileNotFoundError(f"Expected vocals file not found at {vocals_wav}")
        print(f"      Found vocals file.")

        print(f"[3/3] Converting to final output: {output_file.name}")
        if on_progress:
            on_progress("Converting to final output format...")

        if output_file.suffix.lower() == ".wav":
            import shutil
            print(f"      Copying WAV directly...")
            shutil.copy2(vocals_wav, output_file)
        elif output_file.suffix.lower() == ".mp4":
            # Mux original video with vocals-only audio
            ffmpeg_cmd = [
                "ffmpeg", "-y",
                "-i", str(input_file),
                "-i", str(vocals_wav),
                "-c:v", "copy",
                "-map", "0:v:0",
                "-map", "1:a:0",
                "-shortest",
                str(output_file),
            ]
            print(f"      Running ffmpeg (mux video + vocals)...")
            result = subprocess.run(
                ffmpeg_cmd, capture_output=True, encoding="utf-8", errors="replace"
            )
            if result.returncode != 0:
                raise RuntimeError(f"ffmpeg error:\n{result.stderr}")
        else:
            ffmpeg_cmd = [
                "ffmpeg", "-y",
                "-i", str(vocals_wav),
                "-q:a", "2",
                str(output_file),
            ]
            print(f"      Running ffmpeg (convert audio)...")
            result = subprocess.run(
                ffmpeg_cmd, capture_output=True, encoding="utf-8", errors="replace"
            )
            if result.returncode != 0:
                raise RuntimeError(f"ffmpeg error:\n{result.stderr}")

        print(f"Done! Output saved to: {output_file}")
        if on_done:
            on_done(str(output_file))

    except Exception as e:
        if on_error:
            on_error(str(e))


class App:
    def __init__(self, root):
        self.root = root
        self.root.title("Vocal Extractor")
        self.root.geometry("500x300")
        self.root.resizable(False, False)

        self.input_path = tk.StringVar()
        self.output_path = tk.StringVar()
        self.processing = False

        self._build_ui()

    def _build_ui(self):
        main = ttk.Frame(self.root, padding=20)
        main.pack(fill="both", expand=True)

        # Input file
        ttk.Label(main, text="Input File:").grid(row=0, column=0, sticky="w", pady=(0, 5))
        input_frame = ttk.Frame(main)
        input_frame.grid(row=1, column=0, sticky="ew", pady=(0, 15))
        input_frame.columnconfigure(0, weight=1)

        ttk.Entry(input_frame, textvariable=self.input_path).grid(row=0, column=0, sticky="ew")
        ttk.Button(input_frame, text="Browse", command=self._browse_input).grid(row=0, column=1, padx=(5, 0))

        # Output file
        ttk.Label(main, text="Output File:").grid(row=2, column=0, sticky="w", pady=(0, 5))
        output_frame = ttk.Frame(main)
        output_frame.grid(row=3, column=0, sticky="ew", pady=(0, 20))
        output_frame.columnconfigure(0, weight=1)

        ttk.Entry(output_frame, textvariable=self.output_path).grid(row=0, column=0, sticky="ew")
        ttk.Button(output_frame, text="Browse", command=self._browse_output).grid(row=0, column=1, padx=(5, 0))

        main.columnconfigure(0, weight=1)

        # Start button
        self.start_btn = ttk.Button(main, text="Extract Vocals", command=self._start)
        self.start_btn.grid(row=4, column=0, pady=(0, 15))

        # Progress bar
        self.progress = ttk.Progressbar(main, mode="indeterminate")
        self.progress.grid(row=5, column=0, sticky="ew", pady=(0, 5))

        # Status label
        self.status = ttk.Label(main, text="Select a file to get started.", foreground="gray")
        self.status.grid(row=6, column=0, sticky="w")

    def _browse_input(self):
        path = filedialog.askopenfilename(
            title="Select Video/Audio File",
            filetypes=[
                ("Video files", "*.mp4 *.mkv *.avi *.mov *.webm"),
                ("Audio files", "*.mp3 *.wav *.flac *.ogg *.aac"),
                ("All files", "*.*"),
            ],
        )
        if path:
            self.input_path.set(path)
            # Auto-fill output path
            p = Path(path)
            # Match the input format for the default output
            self.output_path.set(str(p.with_name(f"{p.stem}_vocals{p.suffix}")))

    def _browse_output(self):
        path = filedialog.asksaveasfilename(
            title="Save Vocals As",
            defaultextension=".mp4",
            filetypes=[
                ("MP4 Video", "*.mp4"),
                ("MP3 Audio", "*.mp3"),
                ("WAV Audio", "*.wav"),
            ],
        )
        if path:
            self.output_path.set(path)

    def _start(self):
        if self.processing:
            return

        input_path = self.input_path.get().strip()
        output_path = self.output_path.get().strip()

        if not input_path:
            messagebox.showwarning("No Input", "Please select an input file.")
            return
        if not Path(input_path).exists():
            messagebox.showerror("File Not Found", f"File not found:\n{input_path}")
            return
        if not output_path:
            messagebox.showwarning("No Output", "Please select an output file.")
            return

        self.processing = True
        self.start_btn.config(state="disabled")
        self.progress.start(15)

        def on_progress(msg):
            self.root.after(0, lambda: self.status.config(text=msg, foreground="blue"))

        def on_done(path):
            self.root.after(0, self._on_done, path)

        def on_error(err):
            self.root.after(0, self._on_error, err)

        thread = threading.Thread(
            target=extract_vocals,
            args=(input_path, output_path),
            kwargs={"on_progress": on_progress, "on_done": on_done, "on_error": on_error},
            daemon=True,
        )
        thread.start()

    def _on_done(self, path):
        self.processing = False
        self.progress.stop()
        self.start_btn.config(state="normal")
        self.status.config(text="Done!", foreground="green")
        messagebox.showinfo("Complete", f"Vocals saved to:\n{path}")

    def _on_error(self, err):
        self.processing = False
        self.progress.stop()
        self.start_btn.config(state="normal")
        self.status.config(text="Error occurred.", foreground="red")
        messagebox.showerror("Error", f"Something went wrong:\n{err}")


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
