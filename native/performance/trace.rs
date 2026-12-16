//! Opt-in numeric event records. One monotonic origin per process.
//! Never log packet payloads, addresses, names, coordinates or stack contents.
use horizon_protocol::packets::play::Serverbound;
use std::{cell::Cell, sync::OnceLock, time::Instant};

fn origin() -> Option<&'static Instant> {
    static START: OnceLock<Option<Instant>> = OnceLock::new();
    START
        .get_or_init(|| {
            (std::env::var("HERPS_LATENCY_TRACE").as_deref() == Ok("1")).then(Instant::now)
        })
        .as_ref()
}

pub fn mark(label: &'static str, conn: u32, seq: i32, value: i32) {
    if let Some(t) = origin() {
        eprintln!(
            "HERPS6 {} {label} {conn} {seq} {value}",
            t.elapsed().as_micros()
        );
    }
}

pub fn packet(label: &'static str, conn: u32, packet: &Serverbound) -> Option<i32> {
    let (seq, kind) = match packet {
        Serverbound::UseItemOn(p) => (p.sequence, 1),
        Serverbound::PlayerAction(p) if matches!(p.action, 0..=2) => (p.sequence, 2),
        _ => return None,
    };
    origin()?;
    mark(label, conn, seq, kind);
    Some(seq)
}

thread_local! {
    static ACTION: Cell<Option<(u32,i32)>> = const { Cell::new(None) };
}

pub struct Guard {
    conn: u32,
    seq: i32,
    previous: Option<(u32, i32)>,
    end: &'static str,
}

pub fn dispatch(conn: u32, p: &Serverbound) -> Option<Guard> {
    let seq = packet("dispatch", conn, p)?;
    let previous = ACTION.with(|a| a.replace(Some((conn, seq))));
    Some(Guard {
        conn,
        seq,
        previous,
        end: "processed",
    })
}

pub fn tick() -> Option<Guard> {
    origin()?;
    mark("tick", 0, 0, 0);
    Some(Guard {
        conn: 0,
        seq: 0,
        previous: None,
        end: "tick_end",
    })
}

impl Drop for Guard {
    fn drop(&mut self) {
        mark(self.end, self.conn, self.seq, 0);
        if self.end == "processed" {
            ACTION.with(|a| a.set(self.previous));
        }
    }
}

pub fn menu(conn: u32, window: i32) {
    if let Some((who, seq)) = ACTION.with(Cell::get)
        && who == conn
    {
        mark("menu", conn, seq, window);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn action_scope_restores_previous_sequence() {
        ACTION.with(|a| {
            let previous = a.replace(Some((7, 12)));
            {
                let _guard = Guard {
                    conn: 7,
                    seq: 13,
                    previous: a.replace(Some((7, 13))),
                    end: "processed",
                };
                assert_eq!(a.get(), Some((7, 13)));
            }
            assert_eq!(a.replace(previous), Some((7, 12)));
        });
    }
}
