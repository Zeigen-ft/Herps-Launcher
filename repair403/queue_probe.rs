// rustc --edition 2024 -O. Same sync_channel capacity and production
// refill predicate. No rendering, world, socket or protocol costs.
use std::{sync::mpsc::sync_channel, time::{Instant,Duration}, thread};
include!("refill.inc");

fn main() {
    let (tx, rx) = sync_channel(32);
    let baseline = std::env::args().nth(1).unwrap() == "baseline";
    let start = Instant::now();
    let producer = thread::spawn(move || {
        for tick in 0..400 {
            let due = start + Duration::from_millis(tick*50);
            thread::sleep(due.saturating_duration_since(Instant::now()));
            for item in 0..115 {
                tx.send((tick*115+item, due, item==114)).unwrap();
            }
        }
    });
    let mut latencies = Vec::new();
    let mut count = 0;
    let mut frame = 0;
    while count < 400*115 {
        let due = start + Duration::from_secs_f64(frame as f64/60.);
        thread::sleep(due.saturating_duration_since(Instant::now()));
        let drain = Instant::now();
        let mut processed = 0;
        loop {
            let events: Vec<_> = rx.try_iter().take(32).collect();
            if events.is_empty() {break}
            for (id, at, ack) in events {
                assert_eq!(id,count);
                count += 1;
                if ack {latencies.push(at.elapsed().as_micros());}
                processed += 1;
                // Cheap packet handling workload.
                let work = Instant::now();
                while work.elapsed() < Duration::from_micros(3) { std::hint::spin_loop(); }
            }
            if baseline || !refill_allowed(processed, drain.elapsed()) {break}
        }
        frame += 1;
    }
    producer.join().unwrap();
    latencies.sort();
    println!("baseline={baseline} frames={frame} events={count} duration={:?} scheduled-to-consumed us p50={} p95={} p99={} max={}",start.elapsed(),latencies[199],latencies[379],latencies[395],latencies[399]);
}
