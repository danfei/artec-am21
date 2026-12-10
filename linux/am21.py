#!/usr/bin/env python3
"""Receive-only serial mouse capture and offline decode."""
import argparse
from collections import Counter
from datetime import datetime
import fcntl
import json
from pathlib import Path
import signal
import statistics
import struct
import sys
import termios
import time

import serial


def signed(value):
    return value - 256 if value & 128 else value


def decode(data, protocol):
    offset = 0
    frames = []
    skipped = []
    size = 3 if protocol == 'ms' else 5
    while offset < len(data):
        packet = data[offset:offset + size]
        header = packet[0]
        if protocol == 'ms':
            valid = header & 0xc0 == 0x40 and all(b < 64 for b in packet[1:])
        else:
            valid = header & 0xf8 == 0x80
        if not valid:
            skipped.append(offset)
            offset += 1
            continue
        if len(packet) < size:
            break
        buttons = {'L': bool(header & 32), 'R': bool(header & 16)}
        if protocol == 'ms':
            dx = signed(((header & 3) << 6) | packet[1])
            dy = signed(((header & 12) << 4) | packet[2])
        else:
            dx = signed(packet[1]) + signed(packet[3])
            dy = -signed(packet[2]) - signed(packet[4])
            buttons = {key: not bool(header & bit) for key, bit in
                       [('L', 4), ('M', 2), ('R', 1)]}
        frame = dict(offset=offset, hex=packet.hex(' '), dx=dx, dy=dy,
                     buttons=buttons)
        if protocol == 'ms' and data[offset + size:offset + size + 1] in (b'\x00', b'\x20'):
            frame['possible_middle_extension'] = data[offset + size]
            frame['hex'] = data[offset:offset + size + 1].hex(' ')
        frames.append(frame)
        offset += len(bytes.fromhex(frame['hex']))
    return frames, skipped, data[offset:].hex(' ')


def summarize(data, protocol, batches=()):
    frames, skipped, tail = decode(data, protocol)
    edges = {key: {'down': 0, 'up': 0} for key in ('L', 'M', 'R')}
    previous = {}
    for frame in frames:
        for key, pressed in frame['buttons'].items():
            if key in previous and pressed != previous[key]:
                edges[key]['down' if pressed else 'up'] += 1
            previous[key] = pressed
    gaps = [(b['elapsed_ns'] - a['elapsed_ns']) / 1e6
            for a, b in zip(batches, batches[1:])]
    extensions = Counter(f"{f['possible_middle_extension']:02x}"
                         for f in frames if 'possible_middle_extension' in f)
    return dict(bytes=len(data), packets=len(frames),
                frame_byte_ratio=sum(len(bytes.fromhex(f['hex'])) for f in frames) / len(data) if data else None,
                skipped_offsets=skipped, trailing_hex=tail, transitions=edges,
                possible_middle_extensions=dict(extensions),
                first_buttons=frames[0]['buttons'] if frames else {},
                nonzero_x=sum(f['dx'] != 0 for f in frames),
                nonzero_y=sum(f['dy'] != 0 for f in frames),
                sum_abs_x=sum(abs(f['dx']) for f in frames),
                sum_abs_y=sum(abs(f['dy']) for f in frames),
                x_range=[min(f['dx'] for f in frames), max(f['dx'] for f in frames)] if frames else [],
                y_range=[min(f['dy'] for f in frames), max(f['dy'] for f in frames)] if frames else [],
                batch_gap_ms=dict(min=min(gaps), median=statistics.median(gaps), max=max(gaps)) if gaps else None,
                frames=frames)


def line_levels(port):
    try:
        bits = int.from_bytes(fcntl.ioctl(port.fileno(), termios.TIOCMGET, bytes(4)), sys.byteorder)
        return dict(dtr=bool(bits & termios.TIOCM_DTR), rts=bool(bits & termios.TIOCM_RTS))
    except OSError as exc:
        return {'error': str(exc)}


def set_lines(port, state):
    # Keep one supply line asserted during single-line comparisons.
    for attr, value in zip(('dtr', 'rts'), state):
        if value == '1' and not getattr(port, attr):
            setattr(port, attr, True)
    for attr, value in zip(('dtr', 'rts'), state):
        if value == '0' and getattr(port, attr):
            setattr(port, attr, False)


def rx_counters(port):
    # Linux TIOCGICOUNT uses struct serial_icounter_struct (20 native ints).
    try:
        counters = struct.unpack('20i', fcntl.ioctl(port.fileno(), 0x545D, bytes(80)))
    except OSError as exc:
        return {'error': str(exc)}
    return dict(zip(('rx', 'frame', 'overrun', 'parity', 'break', 'buf_overrun'),
                    (counters[index] for index in (4, 6, 7, 8, 9, 10))))


def capture(port, directory, label, seconds, protocol, metadata, quiet):
    base = directory / label
    data = bytearray()
    batches = []
    before = rx_counters(port)
    start = time.monotonic_ns()
    wall = datetime.now().astimezone().isoformat(timespec='milliseconds')
    error = None
    try:
        with base.with_suffix('.bin').open('xb') as raw:
            while time.monotonic_ns() - start < seconds * 1e9:
                chunk = port.read(port.in_waiting or 1)
                if not chunk:
                    continue
                stamp = datetime.now().astimezone().isoformat(timespec='milliseconds')
                batches.append(dict(offset=len(data), length=len(chunk), time=stamp,
                                    elapsed_ns=time.monotonic_ns() - start))
                raw.write(chunk)
                data.extend(chunk)
                if not quiet:
                    print(stamp, chunk.hex(' '), flush=True)
    except BaseException as exc:
        error = f'{type(exc).__name__}: {exc}'
        raise
    finally:
        stats = summarize(data, protocol, batches)
        with base.with_suffix('.json').open('x') as output:
            json.dump(dict(metadata, label=label, started=wall, requested_seconds=seconds,
                           elapsed_seconds=(time.monotonic_ns()-start)/1e9,
                           rx_counters_before=before, rx_counters_after=rx_counters(port),
                           error=error, batches=batches, summary=stats,
                           first_hex=data[:80].hex(' ')), output, indent=2)
        brief = {k: v for k, v in stats.items()
                 if k not in ('frames', 'skipped_offsets')}
        print(label, json.dumps(brief), 'sample', data[:40].hex(' '), flush=True)


def live(args):
    port = serial.Serial(port=None, baudrate=1200, bytesize=int(args.format[0]),
                         parity='N', stopbits=int(args.format[-1]), timeout=.05,
                         exclusive=True, rtscts=False, dsrdtr=False, xonxoff=False)
    port.port = args.port
    port.dtr, port.rts = (v == '1' for v in args.lines)
    directory = Path(args.output)
    directory.mkdir(parents=True, exist_ok=False)

    def record(label, seconds):
        flags = termios.tcgetattr(port.fileno())[2]
        meta = dict(port=args.port, baud=1200, format=args.format,
                    effective_data_bits=7 if flags & termios.CSIZE == termios.CS7 else
                    8 if flags & termios.CSIZE == termios.CS8 else None,
                    effective_stop_bits=2 if flags & termios.CSTOPB else 1,
                    protocol=args.protocol, keep_buffer=args.keep_buffer,
                    dtr_requested=port.dtr, rts_requested=port.rts,
                    driver_readback=line_levels(port))
        capture(port, directory, label, seconds, args.protocol, meta, args.quiet)

    try:
        port.open()
        fcntl.ioctl(port.fileno(), termios.TIOCEXCL)
        record('open', 2)
        if args.init_rts:
            set_lines(port, '10')
            record('rts_low', .2)
            set_lines(port, args.lines)
            record('rts_restored', 2)
        if args.seconds is not None:
            record('capture', args.seconds)
            return
        print('READY: capture LABEL SECONDS | lines 00/01/10/11 | quit', flush=True)
        line_changes = 0
        for command in sys.stdin:
            words = command.split()
            if words == ['quit']:
                break
            if len(words) == 2 and words[0] == 'lines' and words[1] in STATES:
                set_lines(port, words[1])
                line_changes += 1
                record(f'settle_{line_changes}_{words[1]}', 2)
            elif len(words) == 3 and words[0] == 'capture' and words[1].replace('_', '').isalnum():
                seconds = float(words[2])
                if not 0 < seconds <= 120:
                    raise ValueError('duration must be within (0,120] seconds')
                # Do not attribute bytes buffered during idle setup to the action.
                if not args.keep_buffer:
                    port.reset_input_buffer()
                print('START', words[1], flush=True)
                record(words[1], seconds)
            else:
                print('Invalid command', flush=True)
            print('READY', flush=True)
    finally:
        if port.is_open:
            try:
                set_lines(port, '00')
                print('Released DTR/RTS', line_levels(port), flush=True)
            finally:
                port.close()


STATES = ('00', '01', '10', '11')
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--port')
parser.add_argument('--format', choices=('7N1', '8N1', '8N2'), default='7N1')
parser.add_argument('--protocol', choices=('ms', 'pc'), default='ms')
parser.add_argument('--lines', choices=STATES, default='11')
parser.add_argument('--init-rts', action='store_true', help='pulse RTS low after opening in state 11')
parser.add_argument('--output')
parser.add_argument('--seconds', type=float)
parser.add_argument('--quiet', action='store_true')
parser.add_argument('--keep-buffer', action='store_true',
                    help='include queued bytes at the start of each action window')
parser.add_argument('--decode', type=Path)
parser.add_argument('--decode-offset', type=int, default=0,
                    help='start offline decoding at this byte offset')


def interrupt(signum, _frame):
    raise KeyboardInterrupt(signal.Signals(signum).name)


if __name__ == '__main__':
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, interrupt)
    try:
        if args.decode:
            data = args.decode.read_bytes()
            if not 0 <= args.decode_offset <= len(data):
                parser.error('--decode-offset is outside the file')
            print(json.dumps(summarize(data[args.decode_offset:], args.protocol), indent=2))
        elif args.port and args.output and (args.seconds is None or 0 < args.seconds <= 120):
            if args.init_rts and args.lines != '11':
                parser.error('--init-rts requires --lines 11')
            live(args)
        else:
            parser.error('provide --decode or both --port and --output, and a valid duration')
    except (OSError, ValueError, KeyboardInterrupt) as exc:
        print(f'{type(exc).__name__}: {exc}', file=sys.stderr)
        sys.exit(1)
