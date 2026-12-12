"""Serial, bounded-lifetime ExifTool protocol with independent stdout/stderr framing."""
from queue import Empty, Queue
import subprocess
from threading import RLock, Thread
from time import monotonic
from types import SimpleNamespace
from uuid import uuid4


class ExifSession:
    def __init__(self, executable, environment):
        self.lock = RLock()
        self.events = Queue()
        self.process = subprocess.Popen([str(executable), "-stay_open", "True", "-@", "-"],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        env=environment, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.readers = []
        for name, stream in (("out", self.process.stdout), ("err", self.process.stderr)):
            thread = Thread(target=self._read, args=(name, stream), daemon=True)
            thread.start()
            self.readers.append(thread)

    def _read(self, name, stream):
        try:
            while data := stream.read1(65536):
                self.events.put((name, data))
            self.events.put((name, None))
        except OSError as exc:
            self.events.put(("failure", str(exc).encode("utf-8")))

    def run(self, entries, timeout):
        with self.lock:
            identity = str(uuid4().int)
            ready = ("{ready" + identity + "}").encode()
            status_marker = ("ST_STATUS_" + identity + "=").encode()
            arguments = ["-charset", "filename=utf8", *entries, "-echo4",
                         status_marker.decode() + "${status}", "-execute" + identity]
            buffers = {"out": bytearray(), "err": bytearray()}
            deadline = monotonic() + timeout
            try:
                self.process.stdin.write(("\n".join(arguments) + "\n").encode("utf-8"))
                self.process.stdin.flush()
                while True:
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        raise TimeoutError("ExifTool 批处理命令超时")
                    name, data = self.events.get(timeout=remaining)
                    if name == "failure" or data is None:
                        raise RuntimeError("ExifTool 批处理管道意外结束：" +
                                           (data or buffers["err"]).decode("utf-8", errors="replace")[:500])
                    buffers[name].extend(data)
                    output, errors = buffers["out"], buffers["err"]
                    if output.endswith(ready+b"\n") or output.endswith(ready+b"\r\n"):
                        position = errors.rfind(status_marker)
                        if position >= 0 and errors.endswith(b"\n"):
                            code = int(errors[position+len(status_marker):].strip())
                            ending = ready + (b"\r\n" if output.endswith(b"\r\n") else b"\n")
                            return SimpleNamespace(stdout=bytes(memoryview(output)[:-len(ending)]),
                                                   stderr=bytes(memoryview(errors)[:position]), returncode=code)
            except (Empty, TimeoutError) as exc:
                self.close(force=True)
                raise RuntimeError("ExifTool 批处理命令超时，进程已结束") from exc
            except (OSError, ValueError, RuntimeError):
                self.close(force=True)
                raise

    def close(self, force=False):
        with self.lock:
            if self.process.poll() is None:
                if force:
                    self.process.kill()
                else:
                    try:
                        self.process.stdin.write(b"-stay_open\nFalse\n")
                        self.process.stdin.flush()
                    except BrokenPipeError:
                        self.process.kill()
                try:
                    self.process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()
            for reader in self.readers:
                reader.join(timeout=2)
            for stream in (self.process.stdin, self.process.stdout, self.process.stderr):
                stream.close()
