"""Opt-in, local game metrics. Only fixed labels and numbers reach the report."""
from collections import Counter, deque
import ctypes as ct
from datetime import datetime, timezone
import json
import os
import re
import threading
import time

from .core import atomic

TRACE = re.compile(rb"HERPS6 (\d{1,19}) ([a-z_]{1,24}) (\d{1,10}) (-?\d{1,11}) (-?\d{1,11})$")
DURATIONS = {"mesh_us", "gpu_wait_us", "decode_us", "insert_us", "upload_us",
             "oldest_us", "trace_us", "poll_us", "render_us"}
DEPTHS = {"mesh_depth", "net_depth", "decode_depth", "upload_depth"}


def distribution(values):
    """Nearest ranks over individual observations in this report interval."""
    ordered = sorted(values)
    if not ordered:
        return {}
    return {f"p{p}": round(ordered[(len(ordered)*p-1)//100], 3) for p in (50, 95, 99)}


SLOW = re.compile(rb"Horizon: slow (frame|tick) (\d{1,8}(?:\.\d+)?) ms")
EVENTS = (
    (b"block models incomplete", "Block model fallback"),
    (b"missing block model", "Missing block model"),
    (b"content mods not loaded", "Content pack load failed"),
    (b"content not loaded", "Mod content rejected"),
    (b"content from ", "Mod content loaded"),
    (b"multiplayer backlog", "Multiplayer backlog"),
    (b"multiplayer login accepted", "Login accepted"),
    (b"play connection ended", "Connection ended"),
    (b"connection refused", "Connection refused"),
    (b"timed out", "Timeout"),
    (b"can't keep up", "Server behind"),
    (b"device lost", "Graphics device lost"),
    (b"panicked at", "Engine panic"),
    (b"out of memory", "Out of memory"),
    (b"first frame after", "First frame"),
    (b"resources loaded in", "Resources loaded"),
)


class Metrics:
    def __init__(self, trace):
        self.trace = trace
        self.previous = self.tick = None
        self.actions = {}
        self.received = {}
        self.replies = {}
        self.read = {}
        self.applied = {}
        self.latest = 0
        self.last_tick = None
        self.gauges = {}
        self.peak_action = {}
        self.parse_ns = 0
        self.trace_seen = False
        self.stages = deque(maxlen=512)
        self.peaks = {}
        self.frames = 0
        self.timings = []
        self.ticks = []
        self.acks = []
        self.events = Counter()
        self.total = Counter()

    def event(self, name):
        self.events[name] += 1
        self.total[name] += 1

    def record_peak(self, key, value):
        if value >= 0:
            self.peaks[key] = max(value, self.peaks.get(key, 0))

    def remember(self, table, key, value):
        if key not in table and len(table) >= 4096:
            table.pop(next(iter(table)))
            self.event("Trace capacity exceeded")
        table[key] = value

    @staticmethod
    def covered(table, conn, seq):
        for key in list(table):
            if key[0] == conn and key[1] <= seq:
                yield key, table.pop(key)

    def trace_event(self, now, kind, conn, seq, value):
        self.latest = max(self.latest, now)
        key = conn, seq
        if kind in {"intent", "send", "writer_done", "receive", "dispatch", "processed",
                    "reply", "reply_written", "ack_read", "ack", "reconciled", "menu", "content"}:
            if len(self.stages) == self.stages.maxlen:
                self.event("Stage history truncated")
            self.stages.append([now, kind, conn, seq])

        if kind == "session":
            if self.actions:
                self.event("Pending actions at session change")
            self.actions.clear()
            self.read.clear()
            self.applied.clear()
            self.gauges.update(connection=conn, build=seq,
                               engine="4.0.3" if seq == 403 else "unknown",
                               transport="integrated" if value else "remote TCP")
        elif kind == "frame":
            if seq > 0:
                self.gauges.update(render_distance=seq, simulation_distance=value)
            self.frames += 1
            if self.previous is not None and now > self.previous:
                self.frame((now-self.previous)/1000)
            self.previous = now
        elif kind == "state":
            self.gauges.update(focused=bool(seq), paused=bool(value))
            if not seq or value:
                self.event("Unfocused or paused")
        elif kind == "server_role":
            self.gauges.update(server_kind="dedicated" if seq else "integrated", server_paused=bool(value))
        elif kind == "tick":
            if self.last_tick is not None:
                self.record_peak("tick_interval_max_ms", (now-self.last_tick)/1000)
            self.tick = self.last_tick = now
        elif kind == "tick_end" and self.tick is not None:
            self.server_tick((now-self.tick)/1000)
            self.tick = None
        elif kind in DURATIONS:
            self.record_peak(kind[:-3]+"_max_ms", value/1000)
        elif kind in DEPTHS:
            self.record_peak(kind+"_max", value)
            if kind == "net_depth" and seq:
                self.event("Reader at capacity")
        elif kind == "intent":
            self.remember(self.actions, key, {"intent": now})
        elif kind == "send" and key in self.actions:
            action = self.actions[key]
            action["send"] = now
            self.record_peak("intent_to_send_max_ms", (now-action["intent"])/1000)
        elif kind == "writer_done" and key in self.actions:
            action = self.actions[key]
            action["written"] = now
            if "send" in action:
                self.record_peak("write_max_ms", (now-action["send"])/1000)
        elif kind == "receive":
            self.remember(self.received, key, {"receive": now})
        elif kind in ("dispatch", "processed") and key in self.received:
            action = self.received[key]
            action[kind] = now
            start = action.get("dispatch" if kind == "processed" else "receive")
            if start is not None:
                self.record_peak(kind+"_max_ms", (now-start)/1000)
        elif kind == "reply":
            self.record_peak("writer_pending_bytes_max", value)
            for _, action in self.covered(self.received, conn, seq):
                self.record_peak("server_ack_max_ms", (now-action["receive"])/1000)
                if "processed" in action:
                    self.record_peak("processed_to_reply_max_ms", (now-action["processed"])/1000)
            self.remember(self.replies, key, now)
        elif kind == "reply_written":
            start = self.replies.pop(key, None)
            if start is not None:
                self.record_peak("reply_write_max_ms", (now-start)/1000)
        elif kind == "ack_read":
            self.remember(self.read, key, now)
        elif kind == "ack":
            read = self.read.pop(key, None)
            self.remember(self.applied, key, now)
            if read is not None:
                self.record_peak("client_ack_queue_max_ms", (now-read)/1000)
            for (c, n), action in self.covered(self.actions, conn, seq):
                delay = (now-action["intent"])/1000
                if "written" in action:
                    self.record_peak("write_to_ack_max_ms", (now-action["written"])/1000)
                    if read is not None:
                        self.record_peak("write_to_read_max_ms", (read-action["written"])/1000)
                if delay >= 0:
                    if not self.acks or delay > self.peak_action["delay_ms"]:
                        self.peak_action = dict(connection=c, sequence=n, acknowledged_through=seq,
                                                delay_ms=delay, timestamps_us=dict(action, read=read, ack=now))
                    self.acks.append(delay)
        elif kind == "reconciled":
            start = self.applied.pop(key, None)
            if start is not None:
                self.record_peak("reconciliation_max_ms", (now-start)/1000)
                if (self.peak_action.get("connection"), self.peak_action.get("acknowledged_through")) == key:
                    self.peak_action["timestamps_us"]["reconciled"] = now

    def feed(self, raw):
        start = time.perf_counter_ns()
        try:
            return self._feed(raw)
        finally:
            self.parse_ns += time.perf_counter_ns()-start

    def _feed(self, raw):
        line = raw.strip()
        if b"System chat:" in line or b"[CHAT]" in line:
            return True
        match = TRACE.fullmatch(line)
        if match:
            self.trace_seen = self.trace = True
            stamp, kind, conn, seq, value = match.groups()
            self.trace_event(int(stamp), kind.decode("ascii"), int(conn), int(seq), int(value))
            return False
        slow = SLOW.search(line)
        if slow and self.trace_seen:
            return False
        if slow and not self.trace_seen:
            value = float(slow[2])
            if slow[1] == b"frame":
                self.frames += 1
                self.frame(value)
            else:
                self.server_tick(value)
            return False
        lower = line.lower()
        if b"multiplayer login accepted" in lower or b"play connection ended" in lower:
            if self.actions:
                self.event("Pending actions at session change")
            self.actions.clear()
            self.read.clear()
            self.applied.clear()
        if b"multiplayer backlog" in lower:
            for field in ("events", "mesh_pending", "gpu_uploads_pending"):
                number = re.search(rb"\b" + field.encode() + rb"=(\d{1,9})\b", lower)
                if number:
                    self.record_peak("backlog_"+field+"_max", int(number[1]))
        for marker, event in EVENTS:
            if marker in lower:
                self.event(event)
                break
        else:
            if b"mod" in lower and (b"failed" in lower or b"error" in lower):
                self.event("Possible mod error")
        return True

    def frame(self, ms):
        self.timings.append(ms)
        if ms >= 50:
            self.event("Frame >= 50 ms")

    def server_tick(self, ms):
        if ms >= 0:
            self.ticks.append(ms)
            if ms >= 50:
                self.event("Local server tick >= 50 ms")

    def sample(self, duration):
        def peak(values):
            return round(max(values), 2) if values else None
        fps = None
        if self.trace and self.timings and sum(self.timings):
            fps = 1000*len(self.timings)/sum(self.timings)
        elif not self.trace and self.frames and duration > 0:
            fps = self.frames/duration
        data = dict(fps=round(fps,1) if fps is not None else None,
                    frame_max_ms=peak(self.timings), local_tick_max_ms=peak(self.ticks),
                    action_ack_max_ms=peak(self.acks), events=dict(self.events))
        data.update(self.gauges)
        data.update(parser_ms=round(self.parse_ns/1e6, 3), frame_count=len(self.timings),
                    action_count=len(self.acks), pending=len(self.actions),
                    oldest_pending_ms=max(((self.latest-a["intent"])/1000
                                           for a in self.actions.values()), default=0))
        if self.stages:
            data["stages_us"] = list(self.stages)
            self.stages.clear()
        if self.peak_action:
            data["slowest_action"] = self.peak_action
        for label, values in (("frame", self.timings), ("action_ack", self.acks)):
            data.update({label+"_"+k+"_ms": v for k,v in distribution(values).items()})
        self.peak_action = {}
        self.parse_ns = 0
        self.frames = 0
        data.update({key: round(value, 3) for key, value in self.peaks.items()})
        self.peaks.clear()
        self.timings.clear()
        self.acks.clear()
        self.ticks.clear()
        self.events.clear()
        return data


class Memory(ct.Structure):
    _fields_ = [('size',ct.c_uint32), ('faults',ct.c_uint32), ('peak',ct.c_size_t),
                ('working_set',ct.c_size_t), ('rest',ct.c_size_t*6)]


class CounterValue(ct.Structure):
    _fields_ = [('status',ct.c_uint32), ('value',ct.c_double)]


class CounterItem(ct.Structure):
    _fields_ = [('name',ct.c_wchar_p), ('value',CounterValue)]


class WindowsStats:
    """Process CPU normalized across logical CPUs, working set and busiest GPU engine."""
    def __init__(self, pid):
        self.pid = pid
        self.last = None
        self.query = ct.c_void_p()
        self.counter = ct.c_void_p()
        self.kernel = ct.WinDLL("kernel32")
        self.kernel.OpenProcess.restype = ct.c_void_p
        self.handle = ct.c_void_p(self.kernel.OpenProcess(0x1000 | 0x10, False, pid))
        try:
            self.pdh = ct.WinDLL("pdh")
            if not self.pdh.PdhOpenQueryW(None, 0, ct.byref(self.query)):
                path = r"\GPU Engine(*)\Utilization Percentage"
                if not self.pdh.PdhAddEnglishCounterW(self.query, path, 0, ct.byref(self.counter)):
                    self.pdh.PdhCollectQueryData(self.query)
        except (AttributeError, OSError):
            self.counter = None

    def gpu(self):
        if not self.counter or self.pdh.PdhCollectQueryData(self.query):
            return None
        size, count = ct.c_uint32(), ct.c_uint32()
        read = self.pdh.PdhGetFormattedCounterArrayW
        read(self.counter, 0x200, ct.byref(size), ct.byref(count), None)
        if not 0 < size.value <= 16*1024*1024:
            return None
        buf = ct.create_string_buffer(size.value)
        if read(self.counter, 0x200, ct.byref(size), ct.byref(count), buf):
            return None
        items = ct.cast(buf, ct.POINTER(CounterItem))
        values = [items[i].value.value for i in range(count.value)
                  if items[i].value.status in (0,1) and
                  (items[i].name or '').startswith(f'pid_{self.pid}_')]
        return round(max(values),1) if values else None

    def sample(self):
        result = {}
        if self.handle:
            times = [ct.c_uint64() for _ in range(4)]
            if self.kernel.GetProcessTimes(self.handle, *(ct.byref(v) for v in times)):
                now = time.monotonic()
                used = (times[2].value+times[3].value)*1e-7
                if self.last and now > self.last[0]:
                    result['cpu_pct'] = round(100*(used-self.last[1])/(now-self.last[0])/(os.cpu_count() or 1),1)
                self.last = now, used
            mem = Memory()
            mem.size = ct.sizeof(mem)
            if self.kernel.K32GetProcessMemoryInfo(self.handle, ct.byref(mem), mem.size):
                result['ram_mib'] = round(mem.working_set/1048576,1)
        result['gpu_peak_engine_pct'] = self.gpu()
        return result

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
        if self.query:
            self.pdh.PdhCloseQuery(self.query)


class Monitor:
    def __init__(self, path, trace):
        self.path = path
        self.metrics = Metrics(trace)
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.history = deque(maxlen=300)
        self.status = 'Recording'
        self.started = time.monotonic()
        self.utc = datetime.now(timezone.utc).isoformat(timespec='seconds')
        self.error = ''
        self.code = None

    def start(self, child, log):
        self.reader = threading.Thread(target=self.drain, args=(child.stdout, log), daemon=True)
        self.reader.start()
        self.sampler = threading.Thread(target=self.record, args=(child.pid,), daemon=True)
        self.sampler.start()

    def drain(self, stream, log):
        # Drain continuously even if parsing or writing a game log fails.
        with stream:
            for line in iter(lambda: stream.readline(65536), b''):
                keep = True
                try:
                    with self.lock:
                        keep = self.metrics.feed(line)
                except Exception:
                    self.error = 'Some game output could not be measured.'
                if keep:
                    try:
                        log.write(line)
                        log.flush()
                    except OSError:
                        self.error = 'Game log write failed. Check available space.'

    def report(self):
        with self.lock:
            return dict(schema=3, started_utc=self.utc, status=self.status, exit_code=self.code,
                        source='rendered frame intervals' if self.metrics.trace else 'estimated loop FPS and CPU frame time',
                        scope='Game process. Last 300 samples. Null means unavailable.',
                        warning=self.error, totals=dict(self.metrics.total), samples=list(self.history))

    def save(self):
        try:
            atomic(self.path, json.dumps(self.report(), indent=2).encode())
        except OSError:
            self.error = 'Cannot save the report. Check folder permissions and disk space.'

    def record(self, pid):
        stats = None
        last = self.started
        try:
            if os.name == 'nt':
                try:
                    stats = WindowsStats(pid)
                except (OSError, AttributeError):
                    self.error = 'Windows counters unavailable.'
            while True:
                end = self.stop.wait(1)
                info = {}
                if stats and not end:
                    try:
                        info = stats.sample()
                    except Exception:
                        self.error = 'Some performance counters are unavailable.'
                now = time.monotonic()
                with self.lock:
                    row = self.metrics.sample(now-last)
                    row.update(info, seconds=round(now-self.started,2))
                    if not end or row['events'] or row['fps'] is not None or 'stages_us' in row or row['action_count'] or row['local_tick_max_ms'] is not None or not self.history:
                        self.history.append(row)
                last = now
                if end:
                    self.status = 'Game exited'
                    self.save()
                    break
                if len(self.history) == 1 or int(now-self.started)//5 != getattr(self,'saved',0):
                    self.saved = int(now-self.started)//5
                    self.save()
        finally:
            if stats:
                stats.close()

    def finished(self, code):
        if self.reader.is_alive():
            return False
        self.code = code
        self.stop.set()
        return not self.sampler.is_alive()
