"""Deterministic synthetic FIFO stress test, 60 frames/s, 20 ticks/s."""
from collections import deque
from math import ceil
import sys

def replay(distance, windows, seconds=600, slow=False):
    queue, delays = deque(), []
    peak = 0
    # Each tick sends 114 ordered updates and one action response.
    # One column every N ticks shares the stream. Times in frames.
    for frame in range(seconds*60+12000):
        if frame < seconds*60 and frame % 3 == 0:
            if frame//3 % (40-distance) == 0:
                queue.append(('column',frame+ (6 if slow else 1)))
            queue.extend([('update',frame)]*114)
            queue.append(('place' if frame%6 else 'break',frame))
        peak=max(peak,len(queue))
        for _ in range(32*windows):
            if not queue or queue[0][1]>frame:
                break
            kind, start = queue.popleft()
            if kind in ('place','break'):
                delays.append((frame-start+1)*1000/60)
        if frame>=seconds*60 and not queue:
            break
    assert len(delays)==seconds*20
    delays.sort()
    return [peak, *(round(delays[ceil(len(delays)*p)-1],2) for p in (.5,.95,.99,1))]

if __name__=='__main__':
    print('seconds distance slow windows peak_events p50_ms p95_ms p99_ms max_ms')
    for seconds in (115,600):
        for d in (8,12,16,24,32):
            for slow in (False,True):
                for windows in ([1] if '--baseline' in sys.argv else [1,8]):
                    print(seconds,d,slow,windows,*replay(d,windows,seconds,slow))
