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
        let before = Instant::now();
        eprintln!(
            "HERPS6 {} {label} {conn} {seq} {value}",
            t.elapsed().as_micros()
        );
        COST.fetch_add(before.elapsed().as_micros() as u32, Ordering::Relaxed);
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

pub fn enabled() -> bool { origin().is_some() }
pub fn duration(label: &'static str, d: std::time::Duration) {
    mark(label, 0, 0, d.as_micros().min(i32::MAX as u128) as i32);
}
use std::sync::{Arc,Mutex,atomic::{AtomicU32,Ordering}};
static COST: AtomicU32 = AtomicU32::new(0);
pub fn overhead() {
    mark("trace_us", 0, 0, COST.swap(0, Ordering::Relaxed) as i32);
}

#[derive(Clone,Default)]
pub struct Queue(pub u32, Arc<Mutex<std::collections::VecDeque<Instant>>>);
thread_local! {
    static READER: std::cell::RefCell<Option<Queue>> = const { std::cell::RefCell::new(None) };
}
impl Queue {
    pub fn new(local: bool) -> Self {
        static NEXT: AtomicU32 = AtomicU32::new(1);
        let id = NEXT.fetch_add(1, Ordering::Relaxed);
        mark("session", id, 403, local as i32);
        Self(id, Default::default())
    }
    pub fn install(self) {
        if enabled() { READER.with(|r| *r.borrow_mut() = Some(self)); }
    }
    pub fn arriving(sequence: Option<i32>) {
        if !enabled() { return; }
        READER.with(|r| {
            if let Some(q) = r.borrow().as_ref() {
                if let Some(seq) = sequence { mark("ack_read", q.0, seq, 0); }
                q.1.lock().unwrap().push_back(Instant::now());
            }
        });
    }
    pub fn drained(&self, count: usize, capacity: usize) {
        if !enabled() { return; }
        let mut q = self.1.lock().unwrap();
        let age = q.front().map(|t| t.elapsed()).unwrap_or_default();
        let depth = q.len();
        for _ in 0..count { q.pop_front(); }
        drop(q);
        mark("net_depth", self.0, (depth>capacity) as i32, depth.min(capacity) as i32);
        duration("oldest_us", age);
    }
}
