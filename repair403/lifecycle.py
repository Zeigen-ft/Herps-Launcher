"""Join one explicit connection pair. Only subtract times within an endpoint."""
import argparse
import json
from pathlib import Path


def rows(path):
    text = path.read_text(encoding="utf8")
    try:
        doc = json.loads(text)
    except json.JSONDecodeError:
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    return doc.get("samples", [doc])


def stages(samples, conn):
    events = {}
    for sample in samples:
        for stamp, label, cid, seq in sample.get("stages_us", []):
            if cid == conn and label not in ("menu", "content"):
                events.setdefault(seq, {})[label] = stamp
    return events


def elapsed(group, a, b):
    if a in group and b in group:
        return (group[b]-group[a])/1000


def analyze(client, server):
    # The first covering ACK owns all outstanding smaller sequences. A later
    # ACK must not silently replace an unavailable stage in a truncated trace.
    acks = sorted((v["ack"], k) for k, v in client.items() if "ack" in v)
    for seq, c in sorted(client.items()):
        if "intent" not in c:
            continue
        through = next((k for t, k in acks if k >= seq and t >= c["intent"]), None)
        ack = client.get(through, {})
        received = server.get(seq, {})
        reply = server.get(through, {})
        result = dict(sequence=seq, through=through,
                      intent_send=elapsed(c,"intent","send"),
                      write=elapsed(c,"send","writer_done"),
                      dispatch_wait=elapsed(received,"receive","dispatch"),
                      processing=elapsed(received,"dispatch","processed"),
                      server_write=elapsed(reply,"reply","reply_written"),
                      client_queue=elapsed(ack,"ack_read","ack"),
                      reconciliation=elapsed(ack,"ack","reconciled"))
        for label, a, x, b, y in (
                ("intent_ack", c, "intent", ack, "ack"),
                ("wait_for_ack_read", c, "writer_done", ack, "ack_read"),
                ("ack_generation_wait", received, "processed", reply, "reply"),
                ("server_residence", received, "receive", reply, "reply_written")):
            result[label] = (b[y]-a[x])/1000 if x in a and y in b else None
        if result["wait_for_ack_read"] is not None and result["server_residence"] is not None:
            # Both are durations. Includes socket/pipe waiting, parsing,
            # scheduling and trace-boundary error, never pure network RTT.
            result["transport_and_unattributed"] = round(
                result["wait_for_ack_read"]-result["server_residence"], 3)
        yield result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="One connection pair, output in milliseconds")
    p.add_argument("client", type=Path)
    p.add_argument("client_id", type=int)
    p.add_argument("server", type=Path)
    p.add_argument("server_id", type=int)
    args = p.parse_args()
    for action in analyze(stages(rows(args.client), args.client_id),
                          stages(rows(args.server), args.server_id)):
        print(json.dumps(action))
