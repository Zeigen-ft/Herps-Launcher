#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Preferences {
    pub visible: bool,
    pub enabled: [bool; 3],
    pub corner: usize,
}

impl Default for Preferences {
    fn default() -> Self {
        Self {
            visible: true,
            enabled: [true; 3],
            corner: 0,
        }
    }
}

impl Preferences {
    pub fn restore(
        current: Option<&[u8]>,
        old_settings: Option<&[u8]>,
        old_visible: Option<&[u8]>,
    ) -> Self {
        if let Some(&[1, visibility @ 0..=1, flags @ 0..=7, corner @ 0..=3]) = current {
            return Self {
                visible: visibility != 0,
                enabled: [flags & 1 != 0, flags & 2 != 0, flags & 4 != 0],
                corner: usize::from(corner),
            };
        }
        let mut prefs = Self::default();
        if let Some(&[a @ 0..=1, b @ 0..=1, c @ 0..=1, corner @ 0..=3]) = old_settings {
            prefs.enabled = [a != 0, b != 0, c != 0];
            prefs.corner = usize::from(corner);
        }
        prefs.visible = old_visible != Some(&[0]);
        prefs
    }

    pub fn encode(self) -> [u8; 4] {
        let [a, b, c] = self.enabled.map(u8::from);
        [
            1,
            u8::from(self.visible),
            a | b << 1 | c << 2,
            self.corner as u8,
        ]
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn restores_every_supported_setting_combination() {
        for corner in 0..4 {
            for flags in 0..8 {
                for visible in [true, false] {
                    let prefs = Preferences {
                        visible,
                        enabled: [flags & 1 != 0, flags & 2 != 0, flags & 4 != 0],
                        corner,
                    };
                    assert_eq!(
                        Preferences::restore(Some(&prefs.encode()), None, None),
                        prefs
                    );
                }
            }
        }
    }

    #[test]
    fn handles_legacy_and_invalid_storage() {
        let expected = Preferences {
            visible: false,
            enabled: [false, true, false],
            corner: 2,
        };
        assert_eq!(
            Preferences::restore(Some(&[1, 0, 255, 1]), Some(&[0, 1, 0, 2]), Some(&[0])),
            expected
        );
        assert_eq!(
            Preferences::restore(Some(&[9, 0, 0, 0]), Some(&[1, 0, 1, 6]), Some(&[9])),
            Preferences::default()
        );
        assert_eq!(
            Preferences::restore(Some(&expected.encode()), Some(&[1, 1, 1, 0]), Some(&[1])),
            expected
        );
    }
}
