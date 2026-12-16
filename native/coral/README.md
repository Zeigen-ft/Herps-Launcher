# Coral Golem native development build for Herps 3.1

The Round 3 evidence described a sample-only conversion. The original split
Cataclysm 1.21.1-3.33 input reassembled to the digest in ports/build_cataclysm.py.
Studio now recognizes that exact JAR under Java Mods → Convert Java model.
Only the reviewed model, renderer and texture are decompressed for conversion.
The general archive limit stays unchanged. Keep exports private.

Run from the repository root with Python 3.12 and the native toolchain.

    python -m ports.conversion.java_model "$JAR" "$EXPORT" --model-id cataclysm:coral_golem
    cargo test --locked --manifest-path native/port_models/Cargo.toml
    cargo run --locked --manifest-path native/port_models/Cargo.toml --example coral_encounter -- "$EXPORT"

The test harness steps the two arm attacks and a leap with synthetic landing,
sampling 125 poses at 20 Hz. Coral_Golem_Entity.tick checks whether the target
is grounded for leap selection. Leap.tick checks the golem itself for landing.
The simulation uses tick zero on attack selection. Verify this convention
against live Lionfish playback before claiming frame parity. aiStep supplies
the side impact at tick 16 and landing smash at tick 2. EarthQuake and launch
supply the per-victim bonus and push. The original loot table specifies one
crystallized coral fragments item.

The Round 4 staged engine runs this controller on the host. Use the
native-content staging flag and a matching Coral pack. See
[the Round 4 guide](../../docs/porting/ROUND4.md) for installation, current
limitations and the live acceptance procedure. The standalone encounter
example remains a CPU exercise.
