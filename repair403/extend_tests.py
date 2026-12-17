"""Instrument only a disposable staged preview's Rust test fixtures."""
from pathlib import Path
import sys


def extend(root):
    for file, marker, fixture in (
        ("net.rs", "        // First poll promptly, then withhold host polling", "transport_test.rs"),
        ("lan/menu.rs", "    #[test]\n    fn guest_chest_f_swaps_with_the_off_hand()", "inventory_test.rs"),
    ):
        path = root / "crates/horizon-client/src" / file
        text = path.read_text()
        extra = Path(__file__).with_name(fixture).read_text()
        if text.count(marker) != 1 or extra in text:
            raise ValueError("Expected a fresh 4.0.3 preview test tree")
        path.write_text(text.replace(marker, extra+"\n"+marker))


if __name__ == "__main__":
    extend(Path(sys.argv[1]))
